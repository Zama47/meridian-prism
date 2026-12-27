# Meridian для Windows

[Meridian.exe для Windows x64](https://github.com/Zama47/meridian-prism/releases/latest/download/Meridian.exe) — лаунчер с локальным профилем, Java 21, выбором PNG 64 × 64 через CustomSkinLoader 14.27 и автоматической установкой полной сборки Meridian 1.21.1 / NeoForge 21.1.268 из публичных релизов [Kwerd-u](https://github.com/Kwerd-u/meridian-modpack/releases).

## Источник обновлений

Лаунчер не требует GitHub-токена и сам находит актуальный полный комплект:

- Ищет в публичных релизах `Kwerd-u/meridian-modpack` последний тег вида `vX.Y.Z-full`; если API недоступен, использует закреплённый `v1.0.2-full`.
- Предпочитает `meridian-client-manifest.json` (пути относительно папки игры), а при его отсутствии — `meridian-full-manifest.json`.
- Скачивает архив сборки (`meridian-client-v1.0.2.zip`) в `%LOCALAPPDATA%\MeridianLauncher\archive.zip` и манифест в `release.json`, проверяя SHA-512 архива и каждого файла перед записью.

## Что делает лаунчер

- Хранит игру в `%LOCALAPPDATA%\MeridianLauncher\game`; профиль, кэш релиза и журналы лежат рядом.
- Обновляет управляемые файлы полного комплекта: `mods`, `config`, `defaultconfigs`, `kubejs`, `resourcepacks`, `icon.png`. Версия установленных файлов хранится в `game\.meridian-updater\state.json`.
- Сохраняет `options.txt`, миры и сохранения (`saves`), посторонние файлы и изменённые пользователем устаревшие файлы. Удаляет только неизменённые файлы, которых больше нет в новом манифесте. Обновление выполняется транзакционно: с резервными копиями и откатом при ошибке.
- При отсутствии сети использует проверенный локальный кэш манифеста и архива.
- Устанавливает Java 21, Minecraft 1.21.1, библиотеки и NeoForge 21.1.268 при необходимости. При первом запуске нужен интернет.
- По желанию устанавливает CustomSkinLoader и локальный скин для выбранного ника. Локальный профиль не поддерживает Realms и серверы с обязательной проверкой аккаунта Microsoft.

## Сборка EXE из исходников

Нужен Python 3.13. Запустите из каталога с `Meridian.py` и `engine.py`:

```powershell
python -m pip install minecraft-launcher-lib==8.0 Pillow==12.0.0 pyinstaller==6.22.3 requests==2.34.2
python -m PyInstaller --noconfirm --clean --onefile --windowed --collect-data=minecraft_launcher_lib Meridian.py
```

`Meridian.mrpack` больше не используется лаунчером и не встраивается в EXE. Новая версия сборки публикуется в `Kwerd-u/meridian-modpack` с тегом `vX.Y.Z-full`, манифестом и архивом. Для проверки интерфейса без запуска игры: `Meridian.exe --check`.

## Благодарности

Сборка и русификатор основаны на [релизе Kwerd-u v1.0.2-full](https://github.com/Kwerd-u/meridian-modpack/releases/tag/v1.0.2-full). Сведения об авторах переводов и лицензии сохранены в `resourcepacks/Meridian-RU`. Проект не связан с Mojang или Microsoft.
