# forge

Плагин для Claude Code и Codex. Задача проходит путь: требования → план с изучением существующих решений
→ допрос плана → замороженные тесты → код → проверки → максимально критичное ревью с
верификацией находок → аудит безопасности. Ядро не знает ни языка, ни трекера, ни проекта:
языки подключаются пакетами, источник задач — настройкой.

```
/forge:flow <задача | id в трекере | url | путь> [--mode=direct|full] [--review=none|standard|deep] [--no-questions]

intake    любой источник (текст, своя дорожная карта, Redmine, Kaiten, GitHub, GitLab, MCP) -> task.md
spec      analyst (Opus): требования R1..Rn, критерии приёмки "вход -> ожидаемое", [NEEDS CLARIFICATION]
grill     critic (Opus): допрос спецификации, потом плана - [defect] чинится, [decision] решаете вы
plan      planner (Opus): изучение текущего решения, std, библиотек, документации ОС -> дизайн, этапы
stages    test-writer (Sonnet) -> заморозка тестов хуком -> implementer (Sonnet) -> gates -> reviewer
review    standard: reviewer + security параллельно
          deep: 3 reviewer по группам линз + security -> verifier опровергает каждую находку
                -> внешние аудиторы (claude-security, Trail of Bits rust-review), если установлены
```

direct (≈5 файлов, ≈300 строк): основная сессия пишет спецификацию, план и код сама,
критик допрашивает один раз, ревью — по выбранной глубине. full: пять–восемь агентов, каждый
живёт всю задачу и продолжается через SendMessage.

## Установка в Codex

Из корня клонированного репозитория в ветке с поддержкой Codex:

```sh
codex plugin marketplace add .
codex plugin add forge@forge
```

Для проекта на Rust добавьте `codex plugin add forge-rust@forge`. Для Vue и C++
доступны `forge-vue@forge` и `forge-cpp@forge`.

Откройте сеанс Codex в целевом проекте и вызовите `$forge:setup`. Если проект уже
настроен для Claude Code, можно сразу вызвать `$forge:flow <задача>`. Оба клиента
используют `.claude/forge.json` и `.claude/project-map.md`. В Codex также доступны
`$forge:spec`, `$forge:review` и `$forge:audit` с аргументами из таблицы ниже.

Для блокировки правок замороженных тестов через `apply_patch` нужен Python 3
под именем `python` в PATH. В меню `/hooks` Codex проверьте хук Forge и подтвердите
доверие. При недоступной делегации Codex выполняет роли последовательно в одном контексте.

## Команды Claude Code

| Команда | Что делает |
|---|---|
| `/forge:setup` | конфиг `.claude/forge.json` и карта проекта `.claude/project-map.md`: пакеты по путям, источник задач, проверки, глубина ревью, аудиторы |
| `/forge:flow <задача>` | полный цикл |
| `/forge:spec <задача>` | только спецификация с допросом; потом `/forge:flow .forge/.../spec.md` |
| `/forge:review [working \| <rev> \| a..b \| pr:<n> \| branch:<name>] [--deep]` | ревью готовых изменений |
| `/forge:audit [изменения \| пути] [--deep]` | аудит безопасности |

## Состав

| Плагин | Что внутри |
|---|---|
| `forge` | 8 агентов, 5 команд, 7 методик, скрипт `forge.py`, хук заморозки тестов |
| `forge-rust` | код-стайл, архитектура крейтов, изучение решений, backend, systems (unsafe, FFI, Win32/COM, POSIX, macOS), async, безопасность, антипаттерны, чеклист |
| `forge-vue` | Vue 3.5 + TypeScript: слои, состояние, владение подписками, реактивность, граница Tauri (IPC, capabilities, CSP), безопасность, антипаттерны, чеклист |
| `forge-cpp` | C++: дизайн, RAII, ошибки, конкурентность, безопасность и hardening, чеклист |

**Методики** ядра (`craft`, `research`, `requirements`, `tdd`, `critical-review`, `security`,
`intake`) подгружаются агентам при старте через `skills:` во frontmatter. Каждому агенту —
своя: реализатору `craft` + `tdd`, ревьюеру `critical-review` + `craft`, безопаснику `security`.

**Языковой пакет** — один скилл-маршрутизатор с модулями-файлами. Агент вызывает его первым
действием, а маршрутизатор называет модули под задачу (например, для Rust с `unsafe` и tokio:
`style` + `research` + `systems` + `async` + `security`). Модули читаются через Read и не
пересобирают кэш промпта. Вне `/forge:flow` пакеты подхватываются сами при работе с файлами
своего языка (`paths:` во frontmatter).

## Установка

```sh
/plugin marketplace add <путь или github-репозиторий forge>
/plugin install forge@forge
/plugin install forge-rust@forge        # пакеты сами тянут ядро (dependencies)
/plugin install forge-vue@forge

# на одну сессию, без установки
claude --plugin-dir ./plugins/forge --plugin-dir ./plugins/forge-rust
```

Затем в проекте один раз: `/forge:setup`.

Для глубокого ревью можно поставить внешних аудиторов: `claude-security` из официального
маркетплейса и навыки Trail of Bits (`/plugin marketplace add trailofbits/skills`, плагины
`rust-review`, `c-review`, `insecure-defaults`, `supply-chain-risk-auditor`). Их имена
указываются в `review.external`.

## Конфиг проекта

```json
{
  "packs": [
    { "skill": "forge-rust:rust", "paths": ["crates/**", "app/src-tauri/**"] },
    { "skill": "forge-vue:vue", "paths": ["app/src/**"] }
  ],
  "tasks": { "source": "redmine" },
  "docs": ["CLAUDE.md", "docs/architecture.md"],
  "gates": [
    { "name": "rust", "run": "cargo xtask check", "timeout": 1800 },
    { "name": "ui", "run": "cd app && bun run check" }
  ],
  "review": { "depth": "standard", "external": ["claude-security"] },
  "graph": "graphify",
  "commitPerStage": false
}
```

- `tasks.source`: `text`, `file:<путь>` (своя дорожная карта или бэклог), `redmine`, `kaiten`
  (MCP или `KAITEN_TOKEN` + `KAITEN_DOMAIN` в окружении), `github`, `gitlab`, `mcp:<сервер>`.
  В трекер forge ничего не пишет без явной просьбы.
- `.claude/forge.local.json` — личные настройки, всегда вне git; его ключи заменяют ключи
  общего файла целиком.
- `.forge/` (рабочие файлы задач) и `graphify-out/` исключаются из git локально
  (`.git/info/exclude`), `.gitignore` не трогается.

## Откуда такие решения

- **Дорого стоит новый контекст, а не чтение старого** (замеры devflow): агенты живут всю
  задачу, карта проекта вместо повторного изучения, планировщик один раз пишет `context.md`.
- **Вызов скилла посреди сессии пересобирает кэш**: поэтому у агентов методики подгружаются
  при старте (`skills:`), языковой пакет вызывается первым действием, а модули читаются файлами.
- **Тесты замораживает хук**, а не просьба в промпте.
- **Спецификация до плана, план до кода**: идеи spec-driven development (GitHub Spec Kit:
  проверяемые требования, `[NEEDS CLARIFICATION]`), допрос плана по фронтиру решений
  (`grilling` из mattpocock/skills), TDD и «никаких заявлений без свежего вывода команды»
  (obra/superpowers).
- **Ищем максимум, отдаём только подтверждённое**: ревьюеры по линзам (идеи
  pr-review-toolkit: тихие сбои, дизайн типов, тесты), порог уверенности 80+ (feature-dev),
  отдельный verifier, который пытается опровергнуть каждую находку (claude-security,
  Trail of Bits fp-check).
- **Безопасность по классам багов**: для Rust — паники и исчерпание ресурсов от ввода,
  карта достижимости `unsafe`, FFI, отмена в async (по мотивам кластеров Trail of Bits
  rust-review, пересказано своими словами; их материалы под CC-BY-SA 4.0 и не копируются).
- Тексты скиллов и агентов на английском — дешевле по токенам при каждом вызове.

## Свой языковой пакет

```
plugins/forge-<lang>/
  .claude-plugin/plugin.json      "dependencies": ["forge"]
  skills/<lang>/
    SKILL.md                      маршрутизатор: правила проекта главнее, таблица модулей, порядок работы, бюджеты
    style.md  security.md  antipatterns.md  checklist.md  <домены>.md
    forge.example.json            packs + gates по умолчанию
```

Каждый модуль должен быть упомянут в SKILL.md ссылкой — это проверяет `tests/test_plugin_lint.py`.
Пакет добавляется в `.claude-plugin/marketplace.json` и в таблицу стеков в `/forge:setup`.

Новый источник задач — абзац-адаптер в `plugins/forge/skills/intake/SKILL.md`: как прочитать
задачу, комментарии и вложения и что положить в `task.md`.

## Разработка

```sh
python -m pytest tests -q              # скрипт forge.py и линт плагина
claude plugin validate .               # маркетплейс
claude plugin validate plugins/forge   # каждый плагин
```

## Лицензия

MIT.
