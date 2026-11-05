/**
 * Host half of the Claude Code bridge.
 *
 * Reads the layout Claude Code itself uses and feeds it into DeepSeek Harness
 * sessions:
 *   - `<dir>/.claude/CLAUDE.md` (+ `CLAUDE.local.md`) on the way from the project
 *     root to the session working directory, and `~/.claude/CLAUDE.md`, are
 *     rendered into one agent-scoped system-prompt section;
 *   - `.claude/agents/*.md` subagent definitions are listed in that section and
 *     exposed as loadable skills (`claude-agent-<name>`);
 *   - `.claude/skills/<name>/SKILL.md` bundles are exposed through `ctx.skills`
 *     as the `claude-code` provider, so the session skill catalog lists them.
 *
 * Everything is optional: a project without `.claude` contributes nothing.
 */
import { readFile, readdir, stat } from 'node:fs/promises'
import { homedir } from 'node:os'
import { dirname, isAbsolute, join, relative, resolve } from 'node:path'

export const name = 'claude-bridge'

export const inject = ['systemPrompt', 'skills', 'workingDirectory']

const SECTION_NAME = 'claude-code'
const PROVIDER_NAME = 'claude-code'
const AGENT_SKILL_PREFIX = 'claude-agent-'
const AGENT_SKILL_RANK = 140
const SKILL_RANK = 150
const MAX_PROMPT_PREVIEW = 20000
const SKILL_NAME_RE = /^[a-z0-9]+(?:-[a-z0-9]+)*$/

const DEFAULTS = {
  maxBytes: 32768,
  sectionOrder: 9000,
  includeUserClaude: true,
  claudeDirName: '.claude',
  exposeAgentsAsSkills: true,
  refreshIntervalMs: 2000,
}

function readConfig(config) {
  const source = config !== null && typeof config === 'object' ? config : {}
  const number = (value, fallback, min, max) => {
    const parsed = typeof value === 'number' ? value : Number(value)
    if (!Number.isFinite(parsed)) return fallback
    return Math.min(max, Math.max(min, parsed))
  }
  return {
    maxBytes: number(source.maxBytes, DEFAULTS.maxBytes, 0, 4 * 1024 * 1024),
    sectionOrder: number(source.sectionOrder, DEFAULTS.sectionOrder, -1e6, 1e6),
    includeUserClaude: source.includeUserClaude === undefined ? DEFAULTS.includeUserClaude : Boolean(source.includeUserClaude),
    claudeDirName: typeof source.claudeDirName === 'string' && /^[A-Za-z0-9._-]+$/.test(source.claudeDirName)
      ? source.claudeDirName
      : DEFAULTS.claudeDirName,
    exposeAgentsAsSkills: source.exposeAgentsAsSkills === undefined
      ? DEFAULTS.exposeAgentsAsSkills
      : Boolean(source.exposeAgentsAsSkills),
    refreshIntervalMs: number(source.refreshIntervalMs, DEFAULTS.refreshIntervalMs, 0, 60000),
  }
}

/* ------------------------------------------------------------------ */
/* filesystem helpers                                                  */
/* ------------------------------------------------------------------ */

async function statOrUndefined(path) {
  try {
    return await stat(path)
  } catch {
    return undefined
  }
}

async function isDirectory(path) {
  const info = await statOrUndefined(path)
  return info !== undefined && info.isDirectory()
}

async function isFile(path) {
  const info = await statOrUndefined(path)
  return info !== undefined && info.isFile()
}

async function readTextFile(path, maxBytes) {
  try {
    const info = await stat(path)
    if (!info.isFile()) return undefined
    const raw = await readFile(path)
    const clipped = raw.length > maxBytes ? raw.subarray(0, maxBytes) : raw
    return {
      content: clipped.toString('utf8').replace(/^\uFEFF/, ''),
      bytes: clipped.length,
      truncated: raw.length > maxBytes,
      mtimeMs: info.mtimeMs,
    }
  } catch {
    return undefined
  }
}

async function listDir(path) {
  try {
    return await readdir(path, { withFileTypes: true })
  } catch {
    return []
  }
}

/* ------------------------------------------------------------------ */
/* discovery                                                           */
/* ------------------------------------------------------------------ */

async function findProjectRoot(cwd) {
  let current = resolve(cwd)
  for (;;) {
    if (await isDirectory(join(current, '.git'))) return current
    const parent = dirname(current)
    if (parent === current) return resolve(cwd)
    current = parent
  }
}

function directoryChain(cwd, root) {
  const dirs = []
  let current = resolve(cwd)
  for (;;) {
    dirs.push(current)
    if (current === resolve(root)) break
    const parent = dirname(current)
    if (parent === current) break
    current = parent
  }
  return dirs.reverse()
}

function displayPathOf(path, root, home) {
  const absolute = resolve(path)
  const homeRelative = relative(join(home, '.claude'), absolute)
  if (homeRelative.length > 0 && !homeRelative.startsWith('..') && !isAbsolute(homeRelative)) {
    return `~/.claude/${homeRelative.replace(/\\/g, '/')}`
  }
  const projectRelative = relative(root, absolute)
  if (projectRelative.length === 0) return '.'
  if (projectRelative.startsWith('..') || isAbsolute(projectRelative)) return absolute.replace(/\\/g, '/')
  return projectRelative.replace(/\\/g, '/')
}

function parseFrontmatter(text) {
  const source = text.replace(/^\uFEFF/, '')
  if (!source.startsWith('---')) return { data: {}, body: source.trim() }
  const end = source.indexOf('\n---', 3)
  if (end === -1) return { data: {}, body: source.trim() }
  const head = source.slice(3, end)
  const rest = source.slice(end + 4)
  const data = {}
  for (const raw of head.split(/\r?\n/)) {
    const line = raw.trimEnd()
    if (line.trim().length === 0 || line.trim().startsWith('#')) continue
    const match = /^([A-Za-z0-9_.-]+)\s*:\s*(.*)$/.exec(line)
    if (match === null) continue
    let value = match[2].trim()
    if (value.length >= 2 && ((value.startsWith('"') && value.endsWith('"')) || (value.startsWith("'") && value.endsWith("'")))) {
      value = value.slice(1, -1)
    }
    if (value.length === 0 || value === '>' || value === '|') continue
    data[match[1]] = value
  }
  return { data, body: rest.replace(/^\s*\n/, '').trim() }
}

function firstParagraph(markdown) {
  const lines = markdown.split(/\r?\n/)
  const collected = []
  for (const line of lines) {
    const trimmed = line.trim()
    if (trimmed.length === 0) {
      if (collected.length > 0) break
      continue
    }
    if (trimmed.startsWith('#')) continue
    collected.push(trimmed)
  }
  return collected.join(' ').slice(0, 400)
}

function truthyFlag(value, fallback) {
  if (value === undefined) return fallback
  const normalized = String(value).trim().toLowerCase()
  if (['true', 'yes', 'on', '1'].includes(normalized)) return true
  if (['false', 'no', 'off', '0'].includes(normalized)) return false
  return fallback
}

async function collectAgents(dir, root, home, warnings) {
  const agentsDir = join(dir, 'agents')
  const entries = await listDir(agentsDir)
  const agents = []
  for (const entry of entries) {
    if (!entry.isFile() || !entry.name.toLowerCase().endsWith('.md')) continue
    const path = join(agentsDir, entry.name)
    const file = await readTextFile(path, 1024 * 1024)
    if (file === undefined) continue
    const parsed = parseFrontmatter(file.content)
    const fallbackName = entry.name.slice(0, -3)
    const agentName = typeof parsed.data.name === 'string' && parsed.data.name.trim().length > 0
      ? parsed.data.name.trim()
      : fallbackName
    const description = typeof parsed.data.description === 'string' && parsed.data.description.trim().length > 0
      ? parsed.data.description.trim()
      : firstParagraph(parsed.body)
    if (parsed.body.length === 0) {
      warnings.push(`agent ${path} has no instructions`)
      continue
    }
    agents.push({
      name: agentName,
      description,
      model: parsed.data.model,
      tools: parsed.data.tools,
      path,
      displayPath: displayPathOf(path, root, home),
      instructions: parsed.body,
    })
  }
  return agents
}

async function collectSkills(dir, root, home, warnings) {
  const skillsDir = join(dir, 'skills')
  const entries = await listDir(skillsDir)
  const skills = []
  for (const entry of entries) {
    let path
    if (entry.isDirectory()) {
      path = join(skillsDir, entry.name, 'SKILL.md')
      if (!(await isFile(path))) continue
    } else if (entry.isFile() && entry.name.toLowerCase().endsWith('.md')) {
      path = join(skillsDir, entry.name)
    } else {
      continue
    }
    const file = await readTextFile(path, 1024 * 1024)
    if (file === undefined) continue
    const parsed = parseFrontmatter(file.content)
    const fallbackName = entry.isDirectory() ? entry.name : entry.name.slice(0, -3)
    const skillName = typeof parsed.data.name === 'string' && parsed.data.name.trim().length > 0
      ? parsed.data.name.trim()
      : fallbackName
    if (!SKILL_NAME_RE.test(skillName)) {
      warnings.push(`skill ${path} skipped: "${skillName}" is not kebab-case`)
      continue
    }
    const description = typeof parsed.data.description === 'string' && parsed.data.description.trim().length > 0
      ? parsed.data.description.trim()
      : firstParagraph(parsed.body)
    if (description.length === 0) {
      warnings.push(`skill ${path} skipped: no description`)
      continue
    }
    if (parsed.body.length === 0) {
      warnings.push(`skill ${path} skipped: empty body`)
      continue
    }
    skills.push({
      name: skillName,
      description,
      whenToUse: typeof parsed.data.whenToUse === 'string' ? parsed.data.whenToUse.trim() : undefined,
      path,
      displayPath: displayPathOf(path, root, home),
      modelInvocable: !truthyFlag(parsed.data['disable-model-invocation'], false),
      userInvocable: truthyFlag(parsed.data['user-invocable'], true),
      body: parsed.body,
    })
  }
  return skills
}

async function collectClaudeConfig(cwd, config, cache) {
  const home = homedir()
  const root = await findProjectRoot(cwd)
  const dirs = directoryChain(cwd, root)
  const warnings = []

  const groups = []
  if (config.includeUserClaude) {
    groups.push({ dir: join(home, config.claudeDirName), scope: 'user' })
  }
  for (const dir of dirs) {
    groups.push({ dir: join(dir, config.claudeDirName), scope: 'project' })
  }

  const instructionFiles = []
  for (const group of groups) {
    if (!(await isDirectory(group.dir))) continue
    for (const filename of ['CLAUDE.md', 'CLAUDE.local.md']) {
      const path = join(group.dir, filename)
      const file = await readTextFile(path, Math.max(1, config.maxBytes))
      if (file === undefined) continue
      if (file.content.trim().length === 0) continue
      instructionFiles.push({
        path,
        displayPath: displayPathOf(path, root, home),
        content: file.content.trim(),
        bytes: file.bytes,
        truncated: file.truncated,
      })
    }
  }

  const agents = []
  const agentNames = new Set()
  const skills = []
  const skillNames = new Set()
  for (const group of [...groups].reverse()) {
    for (const agent of await collectAgents(group.dir, root, home, warnings)) {
      const key = agent.name.toLowerCase()
      if (agentNames.has(key)) continue
      agentNames.add(key)
      agents.push(agent)
    }
    for (const skill of await collectSkills(group.dir, root, home, warnings)) {
      const key = skill.name.toLowerCase()
      if (skillNames.has(key)) continue
      skillNames.add(key)
      skills.push(skill)
    }
  }
  agents.sort((left, right) => left.name.localeCompare(right.name))
  skills.sort((left, right) => left.name.localeCompare(right.name))

  const model = {
    cwd: resolve(cwd),
    projectRoot: root,
    instructions: instructionFiles,
    agents,
    skills,
    warnings,
    signature: JSON.stringify({
      instructions: instructionFiles.map((file) => [file.path, file.bytes, file.content.length]),
      agents: agents.map((agent) => [agent.path, agent.name]),
      skills: skills.map((skill) => [skill.path, skill.name]),
    }),
  }
  if (cache !== undefined) cache(model.signature)
  return model
}

function emptyModel(cwd) {
  return {
    cwd: resolve(cwd),
    projectRoot: resolve(cwd),
    instructions: [],
    agents: [],
    skills: [],
    warnings: [],
    signature: '[]',
  }
}

function truncateUtf8(text, maxBytes) {
  if (maxBytes <= 0) return ''
  const buffer = Buffer.from(text, 'utf8')
  if (buffer.length <= maxBytes) return text
  return buffer.subarray(0, maxBytes).toString('utf8')
}

function fitInstructions(files, maxBytes) {
  const total = files.reduce((sum, file) => sum + Buffer.byteLength(file.content, 'utf8'), 0)
  if (total <= maxBytes) return files
  const kept = []
  let used = 0
  for (let index = files.length - 1; index >= 0; index -= 1) {
    const file = files[index]
    const bytes = Buffer.byteLength(file.content, 'utf8')
    if (used + bytes <= maxBytes) {
      kept.unshift(file)
      used += bytes
      continue
    }
    if (kept.length === 0 && maxBytes > 0) {
      const content = truncateUtf8(file.content, Math.max(0, maxBytes - 128))
      kept.unshift({
        ...file,
        content: content + '\n\n[truncated by claude-bridge]',
        truncated: true,
        bytes: Buffer.byteLength(content, 'utf8'),
      })
    }
  }
  return kept
}

function escapeCloser(text) {
  return text.replace(/<\/claude-code-project>/gi, '<\\/claude-code-project>')
}

function renderPrompt(model, config) {
  const files = fitInstructions(model.instructions, config.maxBytes)
  const body = []
  if (files.length > 0) {
    body.push([
      'The files below come from the project\'s Claude Code configuration (.claude).',
      'Follow them as project guidance. Later files are more specific and take precedence.',
      'They do not override system, developer, or direct user instructions.',
    ].join('\n'))
    for (const file of files) {
      body.push(`Instructions from: ${file.displayPath}\n<claude-instructions>\n${file.content}\n</claude-instructions>`)
    }
  }
  if (model.agents.length > 0) {
    const lines = [
      'Subagent definitions come from .claude/agents. To delegate work to one of them, load its',
      `skill (\`${AGENT_SKILL_PREFIX}<name>\`) with the skill tool, prime a subagent with that text, and`,
      'append the concrete task to the prompt you pass to the `subagent` tool.',
      '',
    ]
    for (const agent of model.agents) {
      const details = []
      if (agent.model !== undefined) details.push(`model: ${agent.model}`)
      if (agent.tools !== undefined) details.push(`tools: ${agent.tools}`)
      const suffix = details.length > 0 ? ` (${details.join(', ')})` : ''
      lines.push(`- ${agent.name}${suffix} — ${agent.description}\n  definition: ${agent.displayPath}; skill: \`${AGENT_SKILL_PREFIX}${agent.name}\``)
    }
    body.push(lines.join('\n'))
  }
  if (body.length === 0) return ''
  return `<claude-code-project>\n${escapeCloser(body.join('\n\n'))}\n</claude-code-project>`
}

/* ------------------------------------------------------------------ */
/* plugin                                                              */
/* ------------------------------------------------------------------ */

export function apply(ctx, rawConfig) {
  const config = readConfig(rawConfig)
  const logger = ctx.logger !== undefined && typeof ctx.logger.warn === 'function' ? ctx.logger : console
  const warn = (message, error) => {
    if (error === undefined) logger.warn(`claude-bridge: ${message}`)
    else logger.warn(`claude-bridge: ${message}: %o`, error)
  }

  /** @type {Map<string, AgentState>} */
  const states = new Map()
  const skillControls = new Set()
  const modelCache = new Map()
  const disposers = new Map()

  const cachedModel = async (cwd, force = false) => {
    const key = resolve(cwd)
    const entry = modelCache.get(key)
    const now = Date.now()
    if (!force && entry !== undefined && now - entry.time < Math.max(config.refreshIntervalMs, 500)) return entry.model
    try {
      const model = await collectClaudeConfig(key, config)
      modelCache.set(key, { model, time: now })
      if (entry !== undefined && entry.model.signature !== model.signature) {
        for (const control of skillControls) {
          try {
            control.invalidate()
          } catch {
            /* invalidation is best effort */
          }
        }
      }
      return model
    } catch (error) {
      warn(`discovery failed for ${key}`, error)
      return entry?.model ?? emptyModel(key)
    }
  }

  const refreshState = async (state, signal, force = false) => {
    const agent = state.agent
    let cwd = state.cwd
    if (cwd === undefined) {
      try {
        cwd = ctx.workingDirectory.get(agent.session)
      } catch {
        cwd = undefined
      }
    }
    if (cwd === undefined) {
      try {
        cwd = await ctx.workingDirectory.ensure(agent, signal)
      } catch (error) {
        warn(`could not resolve the working directory of session ${agent.id}`, error)
        return
      }
    }
    state.cwd = cwd
    const model = await cachedModel(cwd, force)
    state.model = model
    state.text = renderPrompt(model, config)
    state.updatedAt = Date.now()
  }

  const attachAgent = (agent) => {
    if (states.has(agent.id)) return states.get(agent.id)
    const state = {
      agent,
      cwd: undefined,
      model: emptyModel(ctx.workingDirectory.defaultDirectory ?? process.cwd()),
      text: '',
      updatedAt: 0,
      registered: false,
      error: undefined,
    }
    states.set(agent.id, state)
    const owned = []
    try {
      owned.push(agent.ctx.effect(() => agent.ctx.systemPrompt.section({
        name: SECTION_NAME,
        order: config.sectionOrder,
        interpolate: false,
        text: () => state.text,
      }), 'claude-bridge: prompt section'))
      state.registered = true
    } catch (error) {
      warn(`could not register the prompt section for session ${agent.id}`, error)
    }
    try {
      owned.push(agent.ctx.effect(() => () => {
        states.delete(agent.id)
        disposers.delete(agent.id)
      }, 'claude-bridge: session state'))
    } catch {
      /* the agent context may already be disposed */
    }
    disposers.set(agent.id, owned)
    void refreshState(state, undefined).catch((error) => {
      state.error = error instanceof Error ? error.message : String(error)
    })
    return state
  }

  ctx.effect(() => () => {
    for (const owned of disposers.values()) {
      for (const dispose of owned) {
        try {
          dispose()
        } catch {
          /* already disposed with the agent context */
        }
      }
    }
    disposers.clear()
    states.clear()
    modelCache.clear()
    skillControls.clear()
  }, 'claude-bridge: registrations')

  ctx.on('agent/created', ({ agent }) => {
    attachAgent(agent)
  })

  ctx.on('agent/pre-step', async ({ agent, signal }, next) => {
    const state = states.get(agent.id)
    if (state !== undefined && Date.now() - state.updatedAt >= config.refreshIntervalMs) {
      try {
        await refreshState(state, signal)
      } catch {
        /* keep the last good text */
      }
    }
    return next()
  })

  const agentsService = ctx.get('agents')
  if (agentsService !== undefined && typeof agentsService.list === 'function') {
    for (const agent of agentsService.list()) {
      try {
        attachAgent(agent)
      } catch (error) {
        warn(`could not attach to session ${agent.id}`, error)
      }
    }
  }

  /* ---------------------------------------------------------------- */
  /* skills provider                                                   */
  /* ---------------------------------------------------------------- */

  const provider = {
    name: PROVIDER_NAME,
    async list(options) {
      const cwd = options?.cwd ?? ctx.workingDirectory.defaultDirectory ?? process.cwd()
      try {
        const model = await cachedModel(cwd)
        const candidates = []
        for (const skill of model.skills) {
          candidates.push({
            name: skill.name,
            description: skill.description,
            ...(skill.whenToUse === undefined ? {} : { whenToUse: skill.whenToUse }),
            source: 'claude-code',
            provider: PROVIDER_NAME,
            path: skill.path,
            rank: SKILL_RANK,
            locator: { path: skill.path },
            invocation: { modelInvocable: skill.modelInvocable, userInvocable: skill.userInvocable },
            resourceBase: { kind: 'directory', path: dirname(skill.path) },
          })
        }
        if (config.exposeAgentsAsSkills) {
          for (const agent of model.agents) {
            const skillName = `${AGENT_SKILL_PREFIX}${agent.name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '')}`
            if (!SKILL_NAME_RE.test(skillName)) continue
            candidates.push({
              name: skillName,
              description: `Subagent definition from ${agent.displayPath}: ${agent.description} Load it, then delegate with the subagent tool using this text as the subagent's operating instructions.`,
              source: 'claude-code',
              provider: PROVIDER_NAME,
              path: agent.path,
              rank: AGENT_SKILL_RANK,
              locator: { path: agent.path },
              invocation: { modelInvocable: true, userInvocable: false },
              resourceBase: { kind: 'directory', path: dirname(agent.path) },
            })
          }
        }
        return candidates
      } catch (error) {
        warn('skill discovery failed', error)
        return []
      }
    },
    async get(candidate) {
      const path = candidate?.path ?? candidate?.locator?.path
      if (typeof path !== 'string') return undefined
      const file = await readTextFile(path, 1024 * 1024)
      if (file === undefined) return undefined
      const parsed = parseFrontmatter(file.content)
      if (parsed.body.length === 0) return undefined
      return {
        name: candidate.name,
        description: candidate.description,
        ...(candidate.whenToUse === undefined ? {} : { whenToUse: candidate.whenToUse }),
        source: 'claude-code',
        provider: PROVIDER_NAME,
        path,
        invocation: candidate.invocation ?? { modelInvocable: true, userInvocable: true },
        resourceBase: candidate.resourceBase,
        content: parsed.body,
        metadata: { agent: candidate.name.startsWith(AGENT_SKILL_PREFIX) },
      }
    },
  }

  try {
    ctx.effect(() => ctx.skills.registerProvider((control) => {
      skillControls.add(control)
      return provider
    }), 'claude-bridge: skills provider')
  } catch (error) {
    warn('could not register the skills provider', error)
  }

  /* ---------------------------------------------------------------- */
  /* status endpoint for the sidebar panel                              */
  /* ---------------------------------------------------------------- */

  const describe = (state) => {
    const model = state.model ?? emptyModel(state.cwd ?? process.cwd())
    return {
      sessionId: String(state.agent.id),
      cwd: state.cwd ?? null,
      projectRoot: model.projectRoot,
      registered: state.registered,
      error: state.error ?? null,
      updatedAt: state.updatedAt,
      instructions: model.instructions.map((file) => ({
        displayPath: file.displayPath,
        bytes: file.bytes,
        truncated: file.truncated === true,
        preview: file.content.slice(0, 2000),
      })),
      agents: model.agents.map((agent) => ({
        name: agent.name,
        description: agent.description,
        model: agent.model ?? null,
        tools: agent.tools ?? null,
      })),
      skills: model.skills.map((skill) => ({
        name: skill.name,
        description: skill.description,
        whenToUse: skill.whenToUse ?? null,
      })),
      warnings: model.warnings,
      prompt: state.text.length > MAX_PROMPT_PREVIEW ? state.text.slice(0, MAX_PROMPT_PREVIEW) : state.text,
      promptChars: state.text.length,
    }
  }

  const statusPayload = async (previewDir) => {
    const sessions = []
    for (const state of states.values()) {
      try {
        await refreshState(state, undefined, true)
        sessions.push(describe(state))
      } catch (error) {
        sessions.push({
          sessionId: String(state.agent.id),
          cwd: state.cwd ?? null,
          error: error instanceof Error ? error.message : String(error),
          registered: state.registered,
        })
      }
    }
    let preview
    if (typeof previewDir === 'string' && previewDir.length > 0) {
      try {
        const model = await collectClaudeConfig(previewDir, config)
        preview = {
          cwd: model.cwd,
          projectRoot: model.projectRoot,
          instructions: model.instructions.map((file) => ({ displayPath: file.displayPath, bytes: file.bytes })),
          agents: model.agents.map((agent) => ({ name: agent.name, description: agent.description })),
          skills: model.skills.map((skill) => ({ name: skill.name, description: skill.description })),
          warnings: model.warnings,
        }
      } catch (error) {
        preview = { error: error instanceof Error ? error.message : String(error) }
      }
    }
    return {
      ok: true,
      now: Date.now(),
      defaultDirectory: ctx.workingDirectory.defaultDirectory ?? null,
      skillsProvider: PROVIDER_NAME,
      sessions,
      ...(preview === undefined ? {} : { preview }),
    }
  }

  const handleRequest = async (request, response) => {
    const origin = `http://${request.headers.host ?? '127.0.0.1'}`
    let url
    try {
      url = new URL(request.url ?? '/', origin)
    } catch {
      response.writeHead(400, { 'content-type': 'application/json; charset=utf-8' })
      response.end(JSON.stringify({ ok: false, error: 'bad request url' }))
      return
    }
    if (!url.pathname.endsWith('/status')) {
      response.writeHead(404, { 'content-type': 'application/json; charset=utf-8' })
      response.end(JSON.stringify({ ok: false, error: 'not found' }))
      return
    }
    try {
      const payload = await statusPayload(url.searchParams.get('dir') ?? undefined)
      response.writeHead(200, {
        'content-type': 'application/json; charset=utf-8',
        'cache-control': 'no-store',
      })
      response.end(JSON.stringify(payload))
    } catch (error) {
      response.writeHead(500, { 'content-type': 'application/json; charset=utf-8' })
      response.end(JSON.stringify({ ok: false, error: error instanceof Error ? error.message : String(error) }))
    }
  }

  const webServer = ctx.get('webServer')
  if (webServer !== undefined && typeof webServer.register === 'function') {
    try {
      ctx.effect(() => webServer.register({
        kind: 'prefix',
        path: '/api/claude-bridge',
        handler: (request, response) => {
          void handleRequest(request, response)
        },
      }), 'claude-bridge: status route')
    } catch (error) {
      warn('could not register the status route', error)
    }
  } else {
    warn('the Web server service is unavailable; the sidebar panel cannot read the status endpoint')
  }
}
