import logging
import asyncio
from datetime import datetime, timedelta
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ChatMemberStatus
from telegram.ext import (
    Application,
    CommandHandler,
    ChatMemberHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters,
    ContextTypes,
)

# Токен бота (замените на ваш)
TOKEN = '7685625457:AAEjldAkMnyTIZhBX934tDVc-69wGKvcI84'

# Ссылка на правила
RULES_URL = 'https://example.com/rulespage.html'

# Время ожидания подтверждения правил (в минутах)
CONFIRMATION_TIMEOUT = 5

# Статус пользователей, ожидающих подтверждения {user_id: (join_time, chat_id)}
WAITING_FOR_CONFIRMATION = {}

# Статистика для команды /stats
STATS = {
    "total_joined": 0,  # Общее количество присоединившихся
    "rules_accepted": 0,  # Приняли правила
    "banned": 0,  # Исключено за непрохождение
    "muted": 0  # Ограничено по времени
}

# Настройка логирования
logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
                    level=logging.INFO)
logger = logging.getLogger(__name__)

# Проверка, является ли пользователь админом
async def is_admin(update: Update, context: ContextTypes.DEFAULT_TYPE, user_id: int) -> bool:
    try:
        chat_admins = await context.bot.get_chat_administrators(update.effective_chat.id)
        return any(admin.user.id == user_id for admin in chat_admins)
    except Exception as error:
        logger.error(f"Ошибка при проверке админских прав: {error}")
        return False

# Команда /start
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    welcome_text = (
        "📱 Добро пожаловать в EasyIPA! ⚙️\n\n"
        "Я бот, который помогает управлять чатом для любителей iOS и .ipa файлов. "
        "Ознакомьтесь с нашими правилами, чтобы начать общение:\n"
        f"📜 {RULES_URL}\n\n"
        "Если вы новый участник, нажмите \"Принять правила\" в приветственном сообщении. "
        "Если нужна помощь, напишите /help! 😊"
    )
    keyboard = [[InlineKeyboardButton("📜 Прочитать правила", url=RULES_URL)]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(welcome_text, reply_markup=reply_markup)

# Команда /help
async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    help_text = (
        "ℹ️ EasyIPA — ваш помощник в чате для iOS-энтузиастов! 🤖\n\n"
        "Вот что я умею:\n"
        "👋 Приветствую новых участников и прошу принять правила.\n"
        "🔒 Ограничиваю сообщения до подтверждения правил.\n"
        "⏰ Исключаю тех, кто не принял правила за 5 минут.\n\n"
        "Команды для всех:\n"
        "/start — Приветственное сообщение\n"
        "/help — Показать эту справку\n\n"
        "Команды для админов:\n"
        "/ban <user_id> — Исключить пользователя\n"
        "/unban <user_id> — Разбанить пользователя\n"
        "/mute <user_id> <минуты> — Ограничить отправку сообщений\n"
        "/warn <user_id> <причина> — Выдать предупреждение\n"
        "/stats — Показать статистику чата\n\n"
        f"📜 Правила: {RULES_URL}"
    )
    keyboard = [[InlineKeyboardButton("📜 Прочитать правила", url=RULES_URL)]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(help_text, reply_markup=reply_markup)

# Команда /ban (только для админов)
async def ban(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await is_admin(update, context, update.effective_user.id):
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    args = context.args
    if len(args) < 1:
        await update.message.reply_text("❌ Укажите ID пользователя! Пример: /ban 123456789")
        return

    try:
        user_id = int(args[0])
        await context.bot.ban_chat_member(chat_id=update.effective_chat.id, user_id=user_id)
        await update.message.reply_text(f"🚫 Пользователь ID {user_id} исключён из чата.")
        STATS["banned"] += 1
    except Exception as error:
        logger.error(f"Ошибка при исключении пользователя {user_id}: {error}")
        await update.message.reply_text("❌ Не удалось исключить пользователя. Проверьте ID или права бота.")

# Команда /unban (только для админов)
async def unban(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await is_admin(update, context, update.effective_user.id):
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    args = context.args
    if len(args) < 1:
        await update.message.reply_text("❌ Укажите ID пользователя! Пример: /unban 123456789")
        return

    try:
        user_id = int(args[0])
        await context.bot.unban_chat_member(chat_id=update.effective_chat.id, user_id=user_id)
        await update.message.reply_text(f"✅ Пользователь ID {user_id} разбанен.")
    except Exception as error:
        logger.error(f"Ошибка при разбане пользователя {user_id}: {error}")
        await update.message.reply_text("❌ Не удалось разбанить пользователя. Проверьте ID или права бота.")

# Команда /mute (только для админов)
async def mute(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await is_admin(update, context, update.effective_user.id):
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    args = context.args
    if len(args) < 2:
        await update.message.reply_text("❌ Укажите ID пользователя и длительность (в минутах)! Пример: /mute 123456789 60")
        return

    try:
        user_id = int(args[0])
        duration = int(args[1])
        until_date = datetime.now() + timedelta(minutes=duration)
        await context.bot.restrict_chat_member(
            chat_id=update.effective_chat.id,
            user_id=user_id,
            can_send_messages=False,
            until_date=until_date
        )
        await update.message.reply_text(f"🔇 Пользователь ID {user_id} ограничен на {duration} минут.")
        STATS["muted"] += 1
    except Exception as error:
        logger.error(f"Ошибка при ограничении пользователя {user_id}: {error}")
        await update.message.reply_text("❌ Не удалось ограничить пользователя. Проверьте ID, длительность или права бота.")

# Команда /warn (только для админов)
async def warn(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await is_admin(update, context, update.effective_user.id):
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    args = context.args
    if len(args) < 2:
        await update.message.reply_text("❌ Укажите ID пользователя и причину! Пример: /warn 123456789 Нарушение правил")
        return

    try:
        user_id = int(args[0])
        reason = " ".join(args[1:])
        await context.bot.send_message(
            chat_id=user_id,
            text=f"⚠️ Вы получили предупреждение от администрации EasyIPA!\nПричина: {reason}\n"
                 f"Пожалуйста, соблюдайте правила: {RULES_URL}"
        )
        await update.message.reply_text(f"⚠️ Пользователю ID {user_id} выдано предупреждение: {reason}")
    except Exception as error:
        logger.error(f"Ошибка при отправке предупреждения пользователю {user_id}: {error}")
        await update.message.reply_text("❌ Не удалось отправить предупреждение. Проверьте ID или права бота.")

# Команда /stats (только для админов)
async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await is_admin(update, context, update.effective_user.id):
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    stats_text = (
        "📊 Статистика чата EasyIPA:\n\n"
        f"👥 Всего присоединилось: {STATS['total_joined']}\n"
        f"✅ Приняли правила: {STATS['rules_accepted']}\n"
        f"🚫 Исключено за непрохождение: {STATS['banned']}\n"
        f"🔇 Ограничено по времени: {STATS['muted']}"
    )
    await update.message.reply_text(stats_text)

# Приветствие новых участников
async def greet_new_members(update: Update, context: ContextTypes.DEFAULT_TYPE):
    for member in update.message.new_chat_members:
        STATS["total_joined"] += 1
        if not WAITING_FOR_CONFIRMATION.get(member.id):
            keyboard = [
                [InlineKeyboardButton("✅ Принять правила", callback_data=f"{member.id}:accept")],
                [InlineKeyboardButton("📜 Прочитать правила", url=RULES_URL)]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            text = (
                f"👋 Привет, {member.full_name}! Добро пожаловать в чат EasyIPA! 📱\n\n"
                f"Чтобы начать общение, ознакомьтесь с правилами:\n📜 {RULES_URL}\n\n"
                f"Нажмите \"✅ Принять правила\" в течение {CONFIRMATION_TIMEOUT} минут, "
                "иначе вы будете исключены. 😔"
            )
            
            try:
                await context.bot.restrict_chat_member(
                    chat_id=update.effective_chat.id,
                    user_id=member.id,
                    can_send_messages=False,
                    until_date=None
                )
                WAITING_FOR_CONFIRMATION[member.id] = (datetime.now(), update.effective_chat.id)
                
                await update.message.reply_text(text, reply_markup=reply_markup)

                # Уведомление админам
                admins = await context.bot.get_chat_administrators(update.effective_chat.id)
                admin_ids = [admin.user.id for admin in admins]
                for admin_id in admin_ids:
                    try:
                        await context.bot.send_message(
                            chat_id=admin_id,
                            text=f"🔔 Новый участник: {member.full_name} (ID: {member.id}) присоединился к чату."
                        )
                    except Exception as error:
                        logger.error(f"Ошибка при отправке уведомления админу {admin_id}: {error}")
            except Exception as error:
                logger.error(f"Ошибка при ограничении пользователя {member.id}: {error}")

# Обработка нажатия кнопки
async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    data = query.data.split(':')
    user_id = int(data[0])
    action = data[1]

    if action == 'accept':
        try:
            await context.bot.restrict_chat_member(
                chat_id=query.message.chat_id,
                user_id=user_id,
                can_send_messages=True
            )
            STATS["rules_accepted"] += 1
            del WAITING_FOR_CONFIRMATION[user_id]
            await query.answer("✅ Правила приняты! Добро пожаловать в EasyIPA! 📱", show_alert=True)
            
            # Уведомление админам о принятии правил
            admins = await context.bot.get_chat_administrators(query.message.chat_id)
            admin_ids = [admin.user.id for admin in admins]
            for admin_id in admin_ids:
                try:
                    await context.bot.send_message(
                        chat_id=admin_id,
                        text=f"✅ Пользователь ID {user_id} принял правила!"
                    )
                except Exception as error:
                    logger.error(f"Ошибка при отправке уведомления админу {admin_id}: {error}")
        except Exception as error:
            logger.error(f"Ошибка при снятии ограничений для {user_id}: {error}")
            await query.answer("❌ Что-то пошло не так... Попробуйте снова.", show_alert=True)

# Удаление сообщений от неподтверждённых пользователей
async def remove_messages_from_non_confirmed_users(update: Update, context: ContextTypes.DEFAULT_TYPE):
    sender_id = update.message.from_user.id
    if WAITING_FOR_CONFIRMATION.get(sender_id):
        await context.bot.delete_message(chat_id=update.message.chat_id, message_id=update.message.message_id)

# Проверка таймаута для подтверждения правил
async def check_confirmation_timeout(context: ContextTypes.DEFAULT_TYPE):
    while True:
        current_time = datetime.now()
        for user_id, (join_time, chat_id) in list(WAITING_FOR_CONFIRMATION.items()):
            if current_time - join_time > timedelta(minutes=CONFIRMATION_TIMEOUT):
                try:
                    await context.bot.ban_chat_member(chat_id=chat_id, user_id=user_id)
                    await context.bot.send_message(
                        chat_id=chat_id,
                        text=f"🚫 Пользователь ID {user_id} исключён за непрохождение проверки правил."
                    )
                    STATS["banned"] += 1
                    del WAITING_FOR_CONFIRMATION[user_id]
                except Exception as error:
                    logger.error(f"Ошибка при исключении пользователя {user_id}: {error}")
        await asyncio.sleep(60)

def main() -> None:
    application = Application.builder().token(TOKEN).build()

    # Регистрация команд
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("ban", ban))
    application.add_handler(CommandHandler("unban", unban))
    application.add_handler(CommandHandler("mute", mute))
    application.add_handler(CommandHandler("warn", warn))
    application.add_handler(CommandHandler("stats", stats))
    application.add_handler(ChatMemberHandler(greet_new_members, ChatMemberHandler.CHAT_MEMBER))
    application.add_handler(CallbackQueryHandler(button_callback))
    application.add_handler(MessageHandler(filters.ALL & (~filters.StatusUpdate.ALL), remove_messages_from_non_confirmed_users))

    # Запуск проверки таймаута
    application.job_queue.run_repeating(check_confirmation_timeout, interval=60, first=10)

    # Запуск бота
    application.run_polling()

if __name__ == "__main__":
    main()