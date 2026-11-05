/**
 * Client half of the Claude Code bridge: one left-sidebar entry and its panel.
 *
 * The panel is read-only. It renders what the Host half discovered for every
 * open session — the CLAUDE.md chain, `.claude/agents` definitions, `.claude/skills`
 * bundles — plus the exact text the Host contributes to the system prompt.
 */
window.__ModuleLoader__.load({
  id: '@local/dsh-claude-bridge',
  factory(require) {
    const React = require('react')
    const h = React.createElement
    const NS = 'claudeBridge'
    const ENDPOINT = '/api/claude-bridge/status'
    const POLL_MS = 10000

    const CSS = `
.cbg-panel {
  height: 100%;
  box-sizing: border-box;
  overflow: auto;
  padding: 28px 32px 56px;
  background: var(--dsw-alias-bg-base);
  color: var(--dsw-alias-label-primary);
  font-size: 13px;
  line-height: 1.55;
}
.cbg-column { max-width: 880px; margin: 0 auto; }
.cbg-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; margin-bottom: 8px; }
.cbg-title { margin: 0; font-size: 19px; font-weight: 600; letter-spacing: -0.01em; }
.cbg-subtitle { margin: 4px 0 0; color: var(--dsw-alias-label-secondary); font-size: 13px; }
.cbg-button {
  appearance: none;
  flex: none;
  border: 1px solid var(--dsw-alias-border-l1);
  background: var(--dsw-alias-bg-layer-1);
  color: var(--dsw-alias-label-primary);
  border-radius: 8px;
  padding: 6px 12px;
  font: inherit;
  font-size: 12px;
  cursor: pointer;
}
.cbg-button:hover { border-color: var(--dsw-alias-border-l2); }
.cbg-button[disabled] { color: var(--dsw-alias-label-secondary); cursor: default; }
.cbg-card {
  margin-top: 16px;
  padding: 16px 18px;
  border: 1px solid var(--dsw-alias-border-l1);
  border-radius: 12px;
  background: var(--dsw-alias-bg-layer-1);
}
.cbg-row { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.cbg-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 1px 8px;
  border-radius: 999px;
  background: var(--dsw-alias-bg-layer-2);
  color: var(--dsw-alias-label-secondary);
  font-size: 11.5px;
  white-space: nowrap;
}
.cbg-badge[data-tone="ok"] { color: var(--dsw-alias-state-success-primary); }
.cbg-badge[data-tone="warn"] { color: var(--dsw-alias-state-warn-primary); }
.cbg-badge[data-tone="error"] { color: var(--dsw-alias-state-error-primary); }
.cbg-mono {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace;
  font-size: 12px;
  color: var(--dsw-alias-label-secondary);
  word-break: break-all;
}
.cbg-section { margin-top: 18px; }
.cbg-section-title {
  margin: 0 0 8px;
  font-size: 11.5px;
  font-weight: 600;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--dsw-alias-label-secondary);
}
.cbg-item { padding: 7px 0; border-top: 1px solid var(--dsw-alias-border-l1); }
.cbg-item:first-of-type { border-top: 0; padding-top: 0; }
.cbg-item-name { font-weight: 600; }
.cbg-item-desc { color: var(--dsw-alias-label-secondary); }
.cbg-empty { color: var(--dsw-alias-label-secondary); }
.cbg-details { margin-top: 18px; border-top: 1px solid var(--dsw-alias-border-l1); padding-top: 12px; }
.cbg-summary { cursor: pointer; color: var(--dsw-alias-label-secondary); font-size: 12px; }
.cbg-pre {
  margin: 10px 0 0;
  padding: 12px;
  max-height: 360px;
  overflow: auto;
  border-radius: 8px;
  background: var(--dsw-alias-bg-layer-2);
  color: var(--dsw-alias-label-secondary);
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace;
  font-size: 11.5px;
  line-height: 1.5;
  white-space: pre-wrap;
  word-break: break-word;
}
.cbg-notice { margin-top: 16px; padding: 16px 18px; border: 1px dashed var(--dsw-alias-border-l2); border-radius: 12px; }
.cbg-notice-title { font-weight: 600; margin-bottom: 4px; }
.cbg-error { color: var(--dsw-alias-state-error-primary); }
`

    function formatBytes(bytes) {
      if (typeof bytes !== 'number' || !Number.isFinite(bytes)) return ''
      if (bytes < 1024) return `${bytes} B`
      if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
      return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
    }

    function useTranslate(ctx) {
      const [revision, bump] = React.useReducer((value) => value + 1, 0)
      React.useEffect(() => {
        if (ctx.locale === undefined) return undefined
        return ctx.locale.subscribe(() => bump())
      }, [ctx])
      void revision
      return ctx.locale === undefined ? (key) => key : ctx.locale.bind(NS)
    }

    function useStatus() {
      const [state, setState] = React.useState({ phase: 'loading', data: null, error: null })
      const inFlight = React.useRef(false)
      const load = React.useCallback((silent) => {
        if (inFlight.current) return
        inFlight.current = true
        setState((previous) => ({
          phase: previous.data === null ? 'loading' : 'refreshing',
          data: previous.data,
          error: null,
        }))
        fetch(ENDPOINT, { cache: 'no-store', headers: { accept: 'application/json' } })
          .then((response) => {
            if (!response.ok) throw new Error(`HTTP ${response.status}`)
            return response.json()
          })
          .then((data) => {
            setState({ phase: 'ready', data, error: null })
          })
          .catch((error) => {
            if (silent === true) return
            setState({ phase: 'error', data: null, error: error instanceof Error ? error.message : String(error) })
          })
          .finally(() => {
            inFlight.current = false
          })
      }, [])
      React.useEffect(() => {
        load(false)
        const timer = setInterval(() => load(true), POLL_MS)
        return () => clearInterval(timer)
      }, [load])
      return [state, load]
    }

    function Section(props) {
      return h('div', { className: 'cbg-section' },
        h('div', { className: 'cbg-section-title' }, props.title),
        props.children)
    }

    function Badge(props) {
      return h('span', { className: 'cbg-badge', 'data-tone': props.tone }, props.children)
    }

    function SessionCard({ session, t }) {
      const hasConfig = session.instructions.length > 0 || session.agents.length > 0 || session.skills.length > 0
      return h('div', { className: 'cbg-card' },
        h('div', { className: 'cbg-row' },
          h('strong', null, t('session')),
          h('span', { className: 'cbg-mono' }, session.cwd ?? t('unknown')),
          h('span', { style: { flex: 1 } }),
          h(Badge, { tone: session.registered ? 'ok' : 'warn' }, session.registered ? t('registered') : t('inactive'))),
        h('div', { className: 'cbg-row', style: { marginTop: 6 } },
          h('span', { className: 'cbg-badge' }, `${t('instructions')}: ${session.instructions.length}`),
          h('span', { className: 'cbg-badge' }, `${t('agents')}: ${session.agents.length}`),
          h('span', { className: 'cbg-badge' }, `${t('skills')}: ${session.skills.length}`)),
        !hasConfig && h('p', { className: 'cbg-empty', style: { margin: '12px 0 0' } }, t('noConfig')),

        session.instructions.length > 0 && h(Section, { title: t('instructions') },
          session.instructions.map((file, index) => h('div', { className: 'cbg-item', key: `${file.displayPath}-${index}` },
            h('div', { className: 'cbg-item-name' }, file.displayPath),
            h('div', { className: 'cbg-mono' }, `${formatBytes(file.bytes)}${file.truncated ? ` · ${t('truncated')}` : ''}`)))),

        session.agents.length > 0 && h(Section, { title: t('agents') },
          session.agents.map((agent, index) => h('div', { className: 'cbg-item', key: `agent-${agent.name}-${index}` },
            h('div', { className: 'cbg-item-name' }, agent.name),
            h('div', { className: 'cbg-item-desc' }, agent.description),
            h('div', { className: 'cbg-mono' }, `claude-agent-${agent.name.toLowerCase().replace(/[^a-z0-9]+/g, '-')}`)))),

        session.skills.length > 0 && h(Section, { title: t('skills') },
          session.skills.map((skill, index) => h('div', { className: 'cbg-item', key: `skill-${skill.name}-${index}` },
            h('div', { className: 'cbg-item-name' }, skill.name),
            h('div', { className: 'cbg-item-desc' }, skill.description)))),

        Array.isArray(session.warnings) && session.warnings.length > 0 && h(Section, { title: t('warnings') },
          session.warnings.map((warning, index) => h('div', { className: 'cbg-item cbg-item-desc', key: `warn-${index}` }, warning))),

        session.prompt.length > 0 && h('details', { className: 'cbg-details' },
          h('summary', { className: 'cbg-summary' }, `${t('prompt')} · ${session.promptChars} ${t('chars')}`),
          h('pre', { className: 'cbg-pre' }, session.prompt)))
    }

    const PanelContext = React.createContext(null)

    function Panel() {
      const ctx = React.useContext(PanelContext)
      const t = useTranslate(ctx)
      const [status, load] = useStatus()
      const data = status.data
      const sessions = data !== null && Array.isArray(data.sessions) ? data.sessions : []
      const busy = status.phase === 'loading' || status.phase === 'refreshing'

      return h('div', { className: 'cbg-panel' },
        h('style', null, CSS),
        h('div', { className: 'cbg-column' },
          h('div', { className: 'cbg-head' },
            h('div', null,
              h('h1', { className: 'cbg-title' }, t('panelTitle')),
              h('p', { className: 'cbg-subtitle' }, t('panelSubtitle'))),
            h('button', { className: 'cbg-button', type: 'button', onClick: () => load(false), disabled: busy }, t('refresh'))),

          status.phase === 'error' && h('div', { className: 'cbg-notice' },
            h('div', { className: 'cbg-notice-title cbg-error' }, t('errorTitle')),
            h('div', { className: 'cbg-mono' }, status.error),
            h('div', { style: { marginTop: 10 } },
              h('button', { className: 'cbg-button', type: 'button', onClick: () => load(false) }, t('retry')))),

          status.phase === 'loading' && h('p', { className: 'cbg-empty' }, t('loading')),

          data !== null && sessions.length === 0 && h('div', { className: 'cbg-notice' },
            h('div', { className: 'cbg-notice-title' }, t('noSessionsTitle')),
            h('div', { className: 'cbg-item-desc' }, t('noSessionsBody')),
            data.defaultDirectory !== null && h('div', { className: 'cbg-mono', style: { marginTop: 8 } }, data.defaultDirectory)),

          sessions.map((session, index) => h(SessionCard, { key: session.sessionId ?? `session-${index}`, session: {
            ...session,
            instructions: Array.isArray(session.instructions) ? session.instructions : [],
            agents: Array.isArray(session.agents) ? session.agents : [],
            skills: Array.isArray(session.skills) ? session.skills : [],
            prompt: typeof session.prompt === 'string' ? session.prompt : '',
            promptChars: typeof session.promptChars === 'number' ? session.promptChars : 0,
          }, t })),

          h('p', { className: 'cbg-empty', style: { marginTop: 20, fontSize: 11.5 } }, t('footer')))
      )
    }

    function PanelIcon({ size }) {
      const edge = Number.isFinite(size) && size > 0 ? size : 20
      return h('svg', {
        width: edge,
        height: edge,
        viewBox: '0 0 24 24',
        fill: 'none',
        'aria-hidden': true,
        style: { display: 'block' },
      },
      h('rect', { x: 3.25, y: 3.25, width: 17.5, height: 17.5, rx: 4.5, stroke: 'currentColor', strokeWidth: 1.5 }),
      h('path', { d: 'M7.5 9.25 10.75 12 7.5 14.75', stroke: 'currentColor', strokeWidth: 1.5, strokeLinecap: 'round', strokeLinejoin: 'round' }),
      h('path', { d: 'M12.75 15.25H16.5', stroke: 'currentColor', strokeWidth: 1.5, strokeLinecap: 'round' }))
    }

    const dictionaries = {
      en: {
        panelTitle: 'Claude Code',
        panelSubtitle: 'CLAUDE.md, subagent definitions and skills loaded from .claude',
        refresh: 'Refresh',
        retry: 'Retry',
        loading: 'Reading .claude…',
        errorTitle: 'The status endpoint is unavailable',
        session: 'Session',
        unknown: 'working directory unresolved',
        instructions: 'Instructions',
        agents: 'Agents',
        skills: 'Skills',
        warnings: 'Warnings',
        prompt: 'Text added to the system prompt',
        chars: 'characters',
        truncated: 'truncated',
        registered: 'Prompt section active',
        inactive: 'Prompt section inactive',
        noConfig: 'No CLAUDE.md, agents or skills in this project. Nothing is added to the session.',
        noSessionsTitle: 'No open session yet',
        noSessionsBody: 'Open or start a session; discovery then follows its working directory.',
        footer: 'Read-only view. The Host reads .claude on every step and keeps the last good result.',
      },
      zh: {
        panelTitle: 'Claude Code',
        panelSubtitle: '从 .claude 加载的 CLAUDE.md、子代理定义与技能',
        refresh: '刷新',
        retry: '重试',
        loading: '正在读取 .claude…',
        errorTitle: '状态接口不可用',
        session: '会话',
        unknown: '工作目录未解析',
        instructions: '指令',
        agents: '代理',
        skills: '技能',
        warnings: '警告',
        prompt: '加入系统提示词的文本',
        chars: '字符',
        truncated: '截断',
        registered: '提示词片段已启用',
        inactive: '提示词片段未启用',
        noConfig: '此项目没有 CLAUDE.md、代理或技能，会话不会附加任何内容。',
        noSessionsTitle: '尚未打开会话',
        noSessionsBody: '打开或新建会话后，将按其工作目录读取。',
        footer: '只读视图。宿主在每一步读取 .claude 并保留最近一次成功结果。',
      },
    }

    return {
      inject: ['slots', 'locale'],
      apply(ctx) {
        for (const locale of Object.keys(dictionaries)) {
          ctx.effect(() => ctx.locale.register(NS, locale, dictionaries[locale]), `claude-bridge: locale ${locale}`)
        }

        const t = ctx.locale.bind(NS)
        const withContext = (component) => function SlotEntry(props) {
          return h(PanelContext.Provider, { value: ctx }, h(component, props))
        }

        ctx.slots.inject('sidebar.panellist', () => ctx.slots.register({
          name: 'sidebar.panellist',
          id: 'claude-bridge',
          order: 20,
          label: () => t('panelTitle'),
        }, PanelIcon))

        ctx.slots.inject('main', () => ctx.slots.register({
          name: 'main',
          key: 'claude-bridge',
        }, withContext(Panel)))
      },
    }
  },
})
