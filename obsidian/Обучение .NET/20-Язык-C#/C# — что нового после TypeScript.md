---
неделя: 1
теги: [c-sharp, собеседование]
---

# C# — что нового после TypeScript

Назад: [[Карта обучения]]. Неделя 1 по [[PLAN]].

C# и TypeScript проектировал один человек (Андерс Хейлсберг), поэтому базовый синтаксис, ООП и
дженерики осваиваются сопоставлением. Сюда пишем **только то, чего в TS нет** — остальное
отнимает время и ничего не даёт.

## Сопоставление (один раз, дальше не возвращаемся)

| TypeScript | C# |
|---|---|
| `interface`, `type` | `interface`, `class`, `record` |
| `string \| null` | `string?` (nullable reference types, включены в проекте) |
| `Promise<T>` | `Task<T>` |
| `.map` / `.filter` / `.reduce` | `.Select()` / `.Where()` / `.Aggregate()` |
| discriminated unions | pattern matching, а для результатов сервисов — `OneOf<T, …>` |
| декораторы | атрибуты `[ApiController]`, `[Authorize]` |
| npm | NuGet (версии — в `Directory.Packages.props`, не в `.csproj`) |

## Темы недели — каждая отдельной заметкой

Создавать по [[Шаблон-Тема]], ссылки ниже пока могут быть пустыми:

- [[Значимые и ссылочные типы]] — `struct`/`record struct` против `class`/`record`, стек и куча
- [[Boxing и unboxing]] — где случается незаметно
- [[record против class]] — equality по значению, `with`-выражения
- [[Nullable reference types]] — чем отличается от strict null checks в TS
- [[Коллекции в C#]] — `List`, `Dictionary`, `IEnumerable`, `IReadOnlyList`
- [[LINQ и отложенное выполнение]] — главная тема, см. также [[IEnumerable против IQueryable]]
- [[async await в .NET]] — ThreadPool вместо event loop, `CancellationToken`
- [[IDisposable и using]] — детерминированное освобождение, которого нет в JS
- [[Pattern matching]] — `switch`-выражения, `is`-паттерны
- [[Extension-методы]] — в этом проекте на них построены маппинг и `FilterByUser`

## Соглашения кода проекта (`docs-ru/conventions.md`)

Пишем сразу так, чтобы код не отличался от окружающего:

- .NET 8 / C# 12, file-scoped namespaces, 4 пробела, CRLF, без `this.`
- nullable и implicit usings включены
- комментарии и XML-документация — на русском, XML-докa попадает в Swagger
- в библиотечном коде асинхронные вызовы — с `.ConfigureAwait(false)`, методы принимают
  `CancellationToken`
- подключён `SonarAnalyzer.CSharp`, подавления — точечно, с указанием причины

## Практика

Трек C# на Exercism или 20–30 простых задач — не больше 3 часов за неделю, только чтобы руки
привыкли к синтаксису. Основное время — на [[MiniVizor — журнал]] и разбор datavizor.
