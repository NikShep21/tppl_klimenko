# Интерпретатор Glow

Программа на Python для управления RGB-светодиодами.
Поддерживаются изменение цвета и яркости, включение и выключение
светодиодов, задержки и циклы.

## Запуск

Нужен Python 3.10 или новее. Доступны два режима работы.

Режим симуляции:

```bash
python3 glow/main.py glow/example.glow
```

Режим работы с Arduino:

```bash
python3 glow/main.py glow/example.glow --port /dev/ttyACM0
```
