# PythonlegendBot

A free Telegram bot that teaches Python in English and Hausa. Built with Python, the Gemini API and SQLite.

## Features
- Step-by-step Python lessons that remember each learner's conversation
- Honest feedback on the learner's code
- Progress tracking by topic (`/progress`)
- `/practice` gives exercises on your weakest topic
- English and Hausa modes
- Button menu, 👍/👎 ratings, written feedback and an About page

## Setup
1. Create a bot with @BotFather and get a Gemini API key from Google AI Studio.
2. `pip install -r requirements.txt`
3. Set the environment variables `TELEGRAM_TOKEN`, `GEMINI_KEY` and `GEMINI_MODEL`.
4. Run `python bot.py`

Never commit your keys. This repo ignores `run.sh` and `tutor.db` for that reason.

## Bayani a Hausa
PythonlegendBot malamin Python ne na kyauta a Telegram. Yana koyar da Python da Hausa ko Turanci, yana tunawa da ci gaban ɗalibi, yana ba da atisaye a kan abin da ya fi wahala, kuma yana karɓar ra'ayin masu amfani.

## Author
Abdullahi Abubakar Adam, student at StacStat AI and ML.
Telegram: https://t.me/Arvdull
