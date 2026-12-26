# Meridian для Prism Launcher

[Meridian.exe для Windows x64](https://github.com/Zama47/meridian-prism/releases/download/v1.0.0/Meridian.exe) · локальный профиль, Java 21, выбор PNG 64 × 64 через CustomSkinLoader 14.27. Данные и журналы в `%LOCALAPPDATA%\MeridianLauncher`. Профиль Prism используется только как источник кэшированных файлов. Серверы с обязательной авторизацией Microsoft и Realms недоступны.

Для сборки EXE под Windows используйте Python 3.13 и оригинальный Meridian.mrpack из релиза v1.0.0 рядом с engine.py. Контрольная сумма пакета закреплена в исходниках. Для нового архива обновите её в engine.py и Meridian.py.

```powershell
python -m pip install minecraft-launcher-lib==8.0 Pillow==12.0.0 pyinstaller==6.22.3 requests==2.34.2
python -m PyInstaller --onefile --windowed --collect-data=minecraft_launcher_lib --add-data=Meridian.mrpack:. Meridian.py
```

[Сайт](https://zama47.github.io/meridian-prism/) · [Скачать Meridian.mrpack](https://github.com/Zama47/meridian-prism/releases/latest/download/Meridian.mrpack)

Импортируйте файл через «Добавить экземпляр» → «Импорт». Minecraft 1.21.1, Java 21, NeoForge 21.1.268. Для загрузки модов нужен доступ к Modrinth и CurseForge.

Сборка и русификатор из [релиза Kwerd-u](https://github.com/Kwerd-u/meridian-modpack/releases/tag/v1.0.0). Сведения об авторах переводов и лицензии сохранены в resourcepacks/Meridian-RU. Проект не связан с Mojang или Microsoft.

Для сборки пакета поместите чистый экземпляр Meridian-Prism рядом с каталогом этого репозитория. Нужен файл .minecraft/.meridian-updater/state.json из установленного релиза. Запустите python build.py на Python 3.12+. Скрипт проверяет контрольные суммы и включает только файлы из манифеста и стартовые настройки языка. Публикуйте Meridian.mrpack в Releases отдельно от исходников.
