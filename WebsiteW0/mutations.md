# Мутации W0.2

Значения в редакторе и при проверке импорта выражены в целых единицах или процентах с шагом 1. Для Critical Chance и Instant Conversion это прибавка в процентных пунктах. У процентных усилений Attack, Convert Amount, Gather Amount, Energy и Bee Ability Rate это относительное изменение. Цветом мутации окрашивается номер уровня.

| Ключ | Бонус | Минимум | Максимум на 1-м уровне | Максимум шкалы (25) | Цвет |
|---|---|---:|---:|---:|---|
| attackPct | Attack % | 5 | 10 | 20 | #e83a36 |
| attack | Attack | 1 | 1 | 2 | #e83a36 |
| convertPct | Convert Amount % | 10 | 15 | 30 | #feca41 |
| convert | Convert Amount | 20 | 40 | 80 | #feca41 |
| gatherPct | Gather Amount % | 10 | 20 | 30 | #ceff80 |
| gather | Gather Amount | 2 | 6 | 10 | #ceff80 |
| energy | Energy % | 10 | 30 | 40 | #ac8c58 |
| instant | Instant Conversion % | 8 | 14 | 20 | #f3fe1e |
| speed | Movespeed | 2 | 4 | 6 | #4fb8f0 |
| crit | Critical Chance % | 1 | 1 | 3 | #47cf72 |
| ability | Bee Ability Rate % | 1 | 2 | 5 | #b8a5ed |

Для новой мутации верхнюю границу линейно интерполируем между уровнями 1 и 25. После округления значение n имеет положительную вероятность, когда граница строго больше n − 0,5. Например, на уровне 13 можно получить только +1 Attack, на 14 уже возможен +2. Шкала формулы до 25 не расширяет доступные уровни редактора. Интерфейс позволяет выбрать результат и не симулирует вероятности выпадения. В игре получение мутации снимает Beequip. Ограничений по типу для Attack у Baby и Energy у Photon нет.

Функция validImportedMutation проверяет ключ, единицу шага и полный диапазон. Исходный уровень получения бонуса для этого не нужен. Импортёр данных аккаунта не входит в W0.2.

Проверка из WebsiteW0 — `node tests/mutations.cjs`.

Источники — [Mutation, включая таблицы вероятностей по уровням](https://beeswarmsimulatorwiki.com/wiki/mutation/index.html), [Module:Mutation Stats/data](https://bee-swarm-simulator.fandom.com/wiki/Module:Mutation_Stats/data) и [Mutation/Probability](https://bee-swarm-simulator.fandom.com/wiki/Mutation/Probability). Данные неофициальные. Для Fandom были доступны фрагменты поисковой выдачи, отдельная [страница вероятностей в архиве](https://beeswarmsimulatorwiki.com/wiki/mutation/probability/) не открылась.
