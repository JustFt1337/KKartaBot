# Beequip · проверка W0.2 от 17.12.2026

Для каждого из 41 ключа W0.1 сверены уровень, Equip Limit и условия из вводного описания на индивидуальной странице [Bee Swarm Simulator Wiki](https://beeswarmsimulatorwiki.com/wiki/beequip/index.html). Ссылки ниже. Авторы исходной вики и архива, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Фактические значения сведены в gear.js. Имена, иконки и игровые цвета пчёл берутся из реестра W0.1 с идентификаторами HivePulse. [BSS Index 2.5.0](https://bss-index.vercel.app/api/v1/docs.html) описывает торговые данные и варианты предметов. Правила совместимости из цен или наличия изображения не выводились.

Выбор пересчитывается по виду, уровню, Gifted, типу мутации и остальным ячейкам. Учитывается один предмет в ячейке. По умолчанию моделируется полностью открытый Beequip Case на 15 мест, ёмкость можно передать третьим аргументом. Владелец конкретного аккаунта может иметь меньше мест. Личные запасы, сезонная доступность и числовые бонусы от воска не моделируются. Условие Energy проверяется по типу, а проверка величины мутации относится к редактору. Два варианта Convert Amount дают право на Pink Eraser.

Для Camo Bandana, Icicles и Poinsettia использованы собственные [способности пчёл](https://beeswarmsimulatorwiki.com/wiki/ability-tokens/index.html) с учётом Bomb+ и White Boost. Не учитываются случайные жетоны и эффекты заменяемого предмета. У шести предметов в индивидуальных описаниях указан уровень, лимит и отсутствие цветового ограничения без дополнительных условий. В таблице правил они явно отмечены anyBee. Для новых предметов автоматического разрешения нет. Это проверка по опубликованным описаниям сообщества. Прямой доступ к страницам Fandom и Beequip/Generation не сработал, игрового сервера для независимой проверки нет.

Запуск из WebsiteW0 — `node tests/gear.cjs`. Тест проверяет совпадение множества ключей с реестром, минимальный уровень и лимит каждого предмета, замену без двойного подсчёта, ёмкость кейса, положительные и отрицательные примеры специальных условий.

## Индивидуальные страницы

- [Autumn Sunhat](https://beeswarmsimulatorwiki.com/wiki/autumn-sunhat/index.html)
- [Bandage](https://beeswarmsimulatorwiki.com/wiki/bandage/index.html)
- [Bang Snap](https://beeswarmsimulatorwiki.com/wiki/bang-snap/index.html)
- [Bead Lizard](https://beeswarmsimulatorwiki.com/wiki/bead-lizard/index.html)
- [Beesmas Top](https://beeswarmsimulatorwiki.com/wiki/beesmas-top/index.html)
- [Beesmas Tree Hat](https://beeswarmsimulatorwiki.com/wiki/beesmas-tree-hat/index.html)
- [Beret](https://beeswarmsimulatorwiki.com/wiki/beret/index.html)
- [Bottle Cap](https://beeswarmsimulatorwiki.com/wiki/bottle-cap/index.html)
- [Bubble Light](https://beeswarmsimulatorwiki.com/wiki/bubble-light/index.html)
- [Camo Bandana](https://beeswarmsimulatorwiki.com/wiki/camo-bandana/index.html)
- [Camphor Lip Balm](https://beeswarmsimulatorwiki.com/wiki/camphor-lip-balm/index.html)
- [Candy Ring](https://beeswarmsimulatorwiki.com/wiki/candy-ring/index.html)
- [Charm Bracelet](https://beeswarmsimulatorwiki.com/wiki/charm-bracelet/index.html)
- [Demon Talisman](https://beeswarmsimulatorwiki.com/wiki/demon-talisman/index.html)
- [Electric Candle](https://beeswarmsimulatorwiki.com/wiki/electric-candle/index.html)
- [Elf Cap](https://beeswarmsimulatorwiki.com/wiki/elf-cap/index.html)
- [Festive Wreath](https://beeswarmsimulatorwiki.com/wiki/festive-wreath/index.html)
- [Icicles](https://beeswarmsimulatorwiki.com/wiki/icicles/index.html)
- [Kazoo](https://beeswarmsimulatorwiki.com/wiki/kazoo/index.html)
- [Lei](https://beeswarmsimulatorwiki.com/wiki/lei/index.html)
- [Lump Of Coal](https://beeswarmsimulatorwiki.com/wiki/lump-of-coal/index.html)
- [Paper Angel](https://beeswarmsimulatorwiki.com/wiki/paper-angel/index.html)
- [Paperclip](https://beeswarmsimulatorwiki.com/wiki/paperclip/index.html)
- [Peppermint Antennas](https://beeswarmsimulatorwiki.com/wiki/peppermint-antennas/index.html)
- [Pinecone](https://beeswarmsimulatorwiki.com/wiki/pinecone/index.html)
- [Pink Eraser](https://beeswarmsimulatorwiki.com/wiki/pink-eraser/index.html)
- [Pink Shades](https://beeswarmsimulatorwiki.com/wiki/pink-shades/index.html)
- [Poinsettia](https://beeswarmsimulatorwiki.com/wiki/poinsettia/index.html)
- [Reindeer Antlers](https://beeswarmsimulatorwiki.com/wiki/reindeer-antlers/index.html)
- [Rose Headband](https://beeswarmsimulatorwiki.com/wiki/rose-headband/index.html)
- [Single Mitten](https://beeswarmsimulatorwiki.com/wiki/single-mitten/index.html)
- [Smiley Sticker](https://beeswarmsimulatorwiki.com/wiki/smiley-sticker/index.html)
- [Snow Tiara](https://beeswarmsimulatorwiki.com/wiki/snow-tiara/index.html)
- [Snowglobe](https://beeswarmsimulatorwiki.com/wiki/snowglobe/index.html)
- [Sweatband](https://beeswarmsimulatorwiki.com/wiki/sweatband/index.html)
- [Thimble](https://beeswarmsimulatorwiki.com/wiki/thimble/index.html)
- [Thumbtack](https://beeswarmsimulatorwiki.com/wiki/thumbtack/index.html)
- [Toy Drum](https://beeswarmsimulatorwiki.com/wiki/toy-drum/index.html)
- [Toy Horn](https://beeswarmsimulatorwiki.com/wiki/toy-horn/index.html)
- [Warm Scarf](https://beeswarmsimulatorwiki.com/wiki/warm-scarf/index.html)
- [Whistle](https://beeswarmsimulatorwiki.com/wiki/whistle/index.html)
