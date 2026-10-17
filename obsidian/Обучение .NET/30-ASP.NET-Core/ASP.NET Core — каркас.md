---
неделя: 4
теги: [aspnet, собеседование]
---

# ASP.NET Core — каркас

Назад: [[Карта обучения]]. Фаза 2, недели 4 и 7 по [[PLAN]]. В фазе 1 эти механизмы уже
наблюдались — см. [[Два пути данных]] и [[Граф зависимостей проектов]].

## Темы недели 4 — отдельными заметками

- [[Времена жизни сервисов в DI]] — `Transient`/`Scoped`/`Singleton`, **вопрос со 100%
  вероятностью на собеседовании**
- [[Captive dependency]] — что будет, если `Scoped` DbContext попадёт в `Singleton`
- [[Middleware pipeline]] — почему критичен порядок: `UseExceptionHandler` → `UseRouting` →
  `UseAuthentication` → `UseAuthorization`; прямой аналог middleware в Express
- [[Паттерн Options]] — `IOptions<T>` / `IOptionsSnapshot<T>`, валидация через `IValidateOptions`
  и `ValidateOnStart()`
- [[Привязка модели и валидация]]
- [[ProblemDetails и обработка ошибок]]

## Темы недели 7 (безопасность)

- [[Identity в ASP.NET Core]] — пользователи, роли, claims, схемы аутентификации
- [[Политики авторизации]]
- [[Доступ к данным через FilterByUser]] — ключевая тема проекта, см. [[Путь запроса]]

## Где смотреть в datavizor

Порядок чтения — от компактного к большому:

1. `AscLocal.Sync.Server/DI.cs` (122 строки) — вся сборка DI второго хоста, с русскими
   комментариями. Отличная первая цель.
2. `AscLocal.WebApi/Program.cs` (121) — bootstrap одним списком.
3. `AscLocal.WebApi/Extensions/ServiceCollectionExtensions.cs` (470) — главный файл DI.
   Метод `AddCore` — строка 89, `AddIOptionsInstances` — строка 229.
4. `AscLocal.WebApi/Extensions/ApplicationBuilderExtensions.cs` — `ApplyMigraions()` и CORS.
5. `AscLocal.WebApi/Abstract/CustomControllerBase.cs` + `AscLocal/Services/ServiceBase.cs`.

## Что в этом проекте сделано нетипично

- **Опции регистрируются по шаблону** `Configure<T>` + `IValidateOptions<T>` + `ValidateOnStart()`
  в `AddIOptionsInstances`; валидаторы — в `AscLocal.Configuration.Shared/Options/*/Validators`.
- **Конфигурация приходит из БД**, а не только из `appsettings.json`. Новая опция обязана
  попасть в JSON внутри `EfConfigurationDefaults`, иначе в чистой БД её не будет. Это ADR 0003.
- **Флаги меняют состав сервисов при старте:** `Auth:Enabled` (при `false` `UseAuthentication()`
  не подключается и DefaultPolicy пропускает всех), `SynchronizationClientConnectionOptions:Enabled`,
  `CentralServerHubConnectionOptions:Enabled` + `IsCentral`. Полезный пример того, как
  конфигурация влияет не на поведение, а на граф зависимостей.
- **Сервисы регистрируются вручную** в `AddCore()`, без автосканирования сборок.
- **Декоратор через фабрику:** `CachedArchiveDataRetrievalService` оборачивает
  `ArchiveDataRetrievalService` — см. [[Реальное время и фон]].

## Что сделать в MiniVizor

Связка `Controller → Service` с `OneOf<Dto, NotFound>`, DTO рядом с сервисом, ручной маппинг
extension-методом, класс Options с валидатором и `ValidateOnStart()`. Журнал — в
[[MiniVizor — журнал]].
