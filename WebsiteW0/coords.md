# Hive Layout · сверка W0.2

Система координат проверена по клиенту, двум версиям Atlas и присланному скриншоту 24302.jpg. Все ссылки ниже закреплены на 4bce386 в KonturnayaKarta. Код клиента изучен без запуска и правок.

- В [release, строки 12114–12141](https://github.com/JustFt1337/KonturnayaKarta/blob/4bce3865ebef4d0b7b7792c66c809f1dbc76e0bf/release#L12114-L12141) внешний цикл перебирает x=1…5, внутренний y=1…10, включая пустые Cx,y. Индекс с нуля в этом конкретном массиве равен `(x-1)*10 + y-1`. При редактировании [клиент использует оба ключа](https://github.com/JustFt1337/KonturnayaKarta/blob/4bce3865ebef4d0b7b7792c66c809f1dbc76e0bf/release#L50632-L50649).
- [Старый Atlas, строки 3761–3789](https://github.com/JustFt1337/KonturnayaKarta/blob/4bce3865ebef4d0b7b7792c66c809f1dbc76e0bf/DeobfAttempt/atlas%20super%20old%20build.lua#L3761-L3789) увеличивает экранный X с ростом x и уменьшает экранный Y с ростом y. В [реконструкции R6, строки 64970–65048](https://github.com/JustFt1337/KonturnayaKarta/blob/4bce3865ebef4d0b7b7792c66c809f1dbc76e0bf/DeobfAttempt/rewrite/atlas_v1.2_rewrite_review_r6.lua.txt#L64970-L65048) порядок на экране с единицы равен `(10-y)*5+x`. Выбор привязан к ключу x,y. [Снимок Atlas](https://github.com/JustFt1337/KonturnayaKarta/blob/4bce3865ebef4d0b7b7792c66c809f1dbc76e0bf/DeobfAttempt/rewrite/atlas_v1.2_rewrite_review_r6.lua.txt#L45456-L45465) содержит обе координаты. Порядок обхода pairs не гарантирован, при чтении нужно использовать явные x,y.
- На 24302.jpg внешние размеры сот около 106×92, расстояния между центрами 86–87 по горизонтали и 98 по вертикали. Колонки 2 и 4 подняты на 49. Приближённые координаты левого верхнего угла в области 452×1023 равны `86.5*(x-1)` и `98*(10-y)+49*(x%2)`. Жёлтая рамка занимает около 6 пикселей. Номер уровня располагается снизу слева, предмет снизу справа. Исходные формулы прямоугольной сетки Lua определяют ориентацию. Пропорции взяты из снимка Dashboard.
- [release, строки 12090–12106](https://github.com/JustFt1337/KonturnayaKarta/blob/4bce3865ebef4d0b7b7792c66c809f1dbc76e0bf/release#L12090-L12106) получает FaceOutline как идентификатор текстуры. BodyColor и FaceColor относятся к значку пчелы. В сотах R6 использует RarityColor3, поверх накладывает FaceOutline с оттенком None #1b2a35, Red #ea4b47, Blue #5b9fed, пропускает окрашивание для PrecoloredFace. В старом Atlas исключения Looker и Carpenter. Номер уровня белый либо окрашен по BeeMutationTypes. Числовые значения RarityColor3 и BeeMutationTypes загружаются из модулей игры, в этих файлах их нет. Цвета заливки по JPEG ориентировочны. [Сторонний редактор](https://github.com/carterh1234/BSS-Hive-Builder/blob/main/index.html) использует другую насыщенность. [BSS Tools](https://bss-tools.com/tools/hive-builder) подтверждает шесть категорий и отдельный выбор Gifted. Сверка в Roblox Studio не выполнялась.

Контрольные координаты для асимметричной проверки

| Ячейка | Индекс в release с нуля | Положение |
|---|---:|---|
| C1,1 | 0 | внизу слева |
| C5,1 | 40 | внизу справа |
| C1,10 | 9 | вверху слева |
| C5,10 | 49 | вверху справа |
| C3,5 | 24 | в середине, ниже C3,6 |
| C2,10 | 19 | на полшага выше C1,10 |

Вариант W0.2 использует замеры центральных областей 60×70 на скриншоте, включая видимые эффекты сжатия. Common #ab7931, Rare #dbdbdf, Epic #f6cf16, Legendary #51f3db, Event #a1e56c. Для Mythic взят промежуточный светло-фиолетовый #c6a9f6 из неоднородной области. Для Gifted выбран #fff322. Точные значения Color3 в Studio не подтверждены.
