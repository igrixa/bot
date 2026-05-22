import json
import random
import logging
import asyncio
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder

# --- НАСТРОЙКИ ---
BOT_TOKEN = '8646731027:AAFrab1-UOLuazdhTGcbwoenMrA1A01cDuM'
QUESTIONS_FILE = 'questions.json'

logging.basicConfig(level=logging.INFO)

# --- ЗАГРУЗКА ВОПРОСОВ ---
def load_questions():
    with open(QUESTIONS_FILE, 'r', encoding='utf-8') as f:
        return json.load(f)

QUESTIONS = load_questions()

# --- ХРАНЕНИЕ СОСТОЯНИЙ ПОЛЬЗОВАТЕЛЕЙ ---
# В реальном проекте лучше использовать БД, для демо достаточно словаря в памяти
user_sessions = {}  # {user_id: {'score': int, 'current_question_index': int, 'questions_order': list, 'total_asked': int}}

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# --- КЛАВИАТУРА ДЛЯ ОТВЕТОВ ---
def get_answer_keyboard(options):
    builder = InlineKeyboardBuilder()
    for idx, opt in enumerate(options):
        builder.add(InlineKeyboardButton(text=opt, callback_data=f"ans_{idx}"))
    builder.adjust(1)  # по одной кнопке в ряд
    return builder.as_markup()

# --- НОВАЯ ВИКТОРИНА ---
async def start_new_quiz(user_id: int, chat_id: int):
    # Перемешиваем вопросы для случайного порядка
    questions_order = list(range(len(QUESTIONS)))
    random.shuffle(questions_order)
    user_sessions[user_id] = {
        'score': 0,
        'current_question_index': 0,
        'questions_order': questions_order,
        'total_asked': 0
    }
    await ask_next_question(chat_id, user_id)

async def ask_next_question(chat_id: int, user_id: int):
    session = user_sessions.get(user_id)
    if not session:
        await bot.send_message(chat_id, "❓ Начните викторину командой /quiz")
        return

    idx = session['current_question_index']
    order = session['questions_order']
    if idx >= len(order):
        # Викторина закончена, подводим итог
        score = session['score']
        total = len(order)
        await bot.send_message(
            chat_id,
            f"🏆 Викторина завершена!\n\nВы набрали {score} из {total} очков.\n"
            "Хотите попробовать ещё раз? Напишите /quiz"
        )
        # Удаляем сессию, чтобы можно было начать заново
        del user_sessions[user_id]
        return

    q_id = order[idx]
    q = QUESTIONS[q_id]
    text = f"📺 Вопрос {idx+1} из {len(order)}:\n\n{q['text']}"
    keyboard = get_answer_keyboard(q['options'])
    await bot.send_message(chat_id, text, reply_markup=keyboard)

# --- ОБРАБОТЧИК КОМАНД ---
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    await message.answer(
        "🎬 Привет! Я бот «Киновикторина».\n\n"
        "Я проверю, насколько хорошо ты разбираешься в плохих переводах из кино и сериалов.\n"
        "Отвечай на вопросы, получай объяснения и зарабатывай очки!\n\n"
        "Чтобы начать, напиши /quiz"
    )

@dp.message(Command("help"))
async def cmd_help(message: types.Message):
    await message.answer(
        "📖 Как играть:\n"
        "• /quiz — начать новую викторину\n"
        "• На каждый вопрос будет 4 варианта ответа, выбери один кнопкой\n"
        "• После ответа я покажу правильный вариант и объяснение\n"
        "• В конце викторины увидишь свой результат\n\n"
        "Удачи! 🍀"
    )

@dp.message(Command("quiz"))
async def cmd_quiz(message: types.Message):
    user_id = message.from_user.id
    chat_id = message.chat.id
    # Если пользователь уже в игре — предложим перезапустить
    if user_id in user_sessions:
        await message.answer(
            "⚠️ У вас уже есть активная викторина. Хотите начать заново?\n"
            "Да — напишите /restart, нет — продолжайте отвечать на текущие вопросы."
        )
        return
    await start_new_quiz(user_id, chat_id)

@dp.message(Command("restart"))
async def cmd_restart(message: types.Message):
    user_id = message.from_user.id
    chat_id = message.chat.id
    if user_id in user_sessions:
        del user_sessions[user_id]
    await start_new_quiz(user_id, chat_id)

# --- ОБРАБОТЧИК ОТВЕТОВ (нажатий на инлайн-кнопки)---
@dp.callback_query(lambda c: c.data.startswith('ans_'))
async def process_answer(callback: CallbackQuery):
    user_id = callback.from_user.id
    chat_id = callback.message.chat.id
    message_id = callback.message.message_id

    # Определяем индекс выбранного варианта
    selected_idx = int(callback.data.split('_')[1])

    session = user_sessions.get(user_id)
    if not session:
        await callback.answer("❗ Викторина не активна. Напишите /quiz, чтобы начать.", show_alert=True)
        await callback.message.delete()
        return

    current_q_idx = session['current_question_index']
    order = session['questions_order']
    if current_q_idx >= len(order):
        await callback.answer("Викторина уже завершена. Напишите /quiz для новой игры.", show_alert=True)
        await callback.message.delete()
        return

    q_id = order[current_q_idx]
    question = QUESTIONS[q_id]
    correct_idx = question['correct']
    is_correct = (selected_idx == correct_idx)

    if is_correct:
        session['score'] += 1
        result_text = "✅ Верно!"
    else:
        result_text = f"❌ Неверно. Правильный ответ: {question['options'][correct_idx]}"

    explanation = question['explanation']

    # Отправляем результат в том же сообщении, но удаляем клавиатуру
    try:
        await callback.message.edit_text(
            f"{callback.message.text}\n\n{result_text}\n\n📝 Пояснение: {explanation}",
            reply_markup=None
        )
    except Exception:
        # Если не удалось отредактировать (например, сообщение изменилось), просто отвечаем новым
        await callback.message.answer(
            f"{result_text}\n\n📝 Пояснение: {explanation}"
        )

    # Переходим к следующему вопросу
    session['current_question_index'] += 1
    await ask_next_question(chat_id, user_id)

    await callback.answer()  # закрываем "часики" на кнопке

# --- ЗАПУСК БОТА ---
async def main():
    print("Бот «Киновикторина» запущен...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())