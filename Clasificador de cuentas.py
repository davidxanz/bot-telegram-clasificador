import logging
import os
from telegram import Update, BotCommand
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes, CallbackQueryHandler
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ParseMode

# --- 1. CONFIGURACIÓN ---
TOKEN = "8280025615:AAEtDnuJ0u6ZvROBMpv3L-5QhWrJ8KG7T_c"

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO
)
logger = logging.getLogger(__name__)


# --- FUNCIÓN POST-INICIO ---
async def post_init(application: Application):
    """Registra los comandos del bot en Telegram al iniciar."""
    await application.bot.set_my_commands([
        BotCommand('start', 'Inicia una nueva sesión y pide el archivo'),
        BotCommand('add', 'Añade más cuentas a la sesión actual'),
        BotCommand('summary', 'Muestra un resumen de las cuentas'),
        BotCommand('user', 'Añade/actualiza el usuario de la cuenta actual'),
        BotCommand('token', 'Añade/actualiza el token de la cuenta actual'),
        BotCommand('clear', 'Limpia la sesión y borra los datos'),
    ])


# --- 2. FUNCIONES AUXILIARES ---

async def display_current_account(update: Update, context: ContextTypes.DEFAULT_TYPE, chat_id: int):
    """Muestra la cuenta actual con toda la información y botones."""
    user_id = update.effective_user.id
    if user_id not in context.bot_data or not context.bot_data[user_id].get('accounts'):
        return

    user_session = context.bot_data[user_id]
    accounts = user_session['accounts']
    current_index = user_session['current_index']

    account = accounts[current_index]

    # --- Formato del mensaje ---
    message_text = f"➡️ **Cuenta {current_index + 1} de {len(accounts)}**\n\n"
    if account.get('new_user'):
        message_text += f"<b>Usuario:</b>\n<code>{account['new_user']}</code>\n"
    message_text += (
        f"<b>Contraseña:</b>\n<code>{account['password']}</code>\n\n"
        f"<b>Email:</b>\n<code>{account['email']}</code>\n"
        f"<b>Contraseña Email:</b>\n<code>{account['email_pass']}</code>\n\n"
        f"<b>Proxy Host:</b>\n<code>{account['proxy_host']}</code>\n"
        f"<b>Proxy Port:</b>\n<code>{account['proxy_port']}</code>\n\n"
        f"<b>User Agent:</b>\n<code>{account['user_agent']}</code>\n\n"
        f"<b>Session Data:</b>\n<code>{account['session']}</code>\n\n"
    )
    if account.get('token_data'):
        message_text += f"<b>Token Info:</b>\n<pre>{account['token_data']}</pre>\n"

    # --- Creación de botones ---
    status_keyboard = [
        InlineKeyboardButton("✅ Live", callback_data=f"status_live"),
        InlineKeyboardButton("🚫 Shadowban", callback_data=f"status_sb"),
        InlineKeyboardButton("⚠️ Proxy Error", callback_data=f"status_proxyerror"),
    ]
    nav_keyboard = []
    if current_index > 0:
        nav_keyboard.append(InlineKeyboardButton("<< Back", callback_data="nav_back"))
    if current_index < len(accounts) - 1:
        nav_keyboard.append(InlineKeyboardButton("Next >>", callback_data="nav_next"))
    keyboard = [status_keyboard, nav_keyboard]
    reply_markup = InlineKeyboardMarkup(keyboard)

    # --- Envío o edición del mensaje ---
    query = update.callback_query
    last_message_id = user_session.get('last_message_id')
    try:
        if query:
            await query.edit_message_text(text=message_text, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        elif last_message_id:
            await context.bot.edit_message_text(
                chat_id=chat_id, message_id=last_message_id, text=message_text,
                reply_markup=reply_markup, parse_mode=ParseMode.HTML
            )
        else:
            message = await context.bot.send_message(chat_id=chat_id, text=message_text, reply_markup=reply_markup,
                                                     parse_mode=ParseMode.HTML)
            user_session['last_message_id'] = message.message_id
    except Exception as e:
        logger.warning(f"No se pudo editar el mensaje. Enviando uno nuevo. Error: {e}")
        message = await context.bot.send_message(chat_id=chat_id, text=message_text, reply_markup=reply_markup,
                                                 parse_mode=ParseMode.HTML)
        user_session['last_message_id'] = message.message_id


async def generate_final_report(update: Update, context: ContextTypes.DEFAULT_TYPE, chat_id: int):
    """Genera y envía el recuento final que se puede copiar."""
    user_id = update.effective_user.id
    if user_id not in context.bot_data: return

    results = context.bot_data[user_id]['results']

    copy_text = (
        f"Resumen de la sesión:\n\n"
        f"✅ Cuentas Live: {results['live']}\n"
        f"🚫 Cuentas Shadowban: {results['sb']}"
    )

    report_text = (
        "🎉 **Proceso finalizado** 🎉\n\n"
        "Haz clic en el texto de abajo para copiar el resumen:\n"
        f"<code>{copy_text}</code>\n\n"
        f"⚠️ _Errores de Proxy: {results['proxyerror']}_\n\n"
        "Puedes usar /add para añadir más cuentas o /clear para empezar de nuevo."
    )

    query = update.callback_query
    if query:
        await query.edit_message_text(text=report_text, parse_mode=ParseMode.HTML)
    else:
        await context.bot.send_message(chat_id=chat_id, text=report_text, parse_mode=ParseMode.HTML)


# --- 3. MANEJADORES DE COMANDOS Y ACCIONES ---

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Inicia una nueva sesión y pide el archivo .txt."""
    context.user_data['is_adding'] = False
    await update.message.reply_html(
        f"¡Hola, {update.effective_user.mention_html()}! 👋\n\nPara iniciar una **nueva sesión**, envíame el archivo `.txt`.",
    )


async def add(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Prepara al bot para añadir más cuentas, guardando IDs de mensajes para borrar."""
    context.user_data['is_adding'] = True
    context.user_data['delete_ids'] = [update.message.message_id]
    reply_message = await update.message.reply_text(
        "Listo para añadir más cuentas. Por favor, envíame el nuevo archivo `.txt`.")
    context.user_data['delete_ids'].append(reply_message.message_id)


async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Procesa el archivo .txt, limpiando el chat si se están añadiendo cuentas."""
    user_id = update.effective_user.id
    chat_id = update.effective_chat.id
    is_adding = context.user_data.pop('is_adding', False)

    document = update.message.document
    if not document.file_name.lower().endswith('.txt'):
        await update.message.reply_text("Formato incorrecto. Por favor, envía un archivo `.txt`.")
        return

    messages_to_delete = [update.message.message_id]
    if is_adding:
        messages_to_delete.extend(context.user_data.pop('delete_ids', []))
        if user_id in context.bot_data:
            user_session = context.bot_data[user_id]
            if user_session['current_index'] >= len(user_session['accounts']) and user_session.get('last_message_id'):
                messages_to_delete.append(user_session['last_message_id'])
                user_session['last_message_id'] = None

    file_content = (await (await document.get_file()).download_as_bytearray()).decode('utf-8')
    lines = file_content.strip().splitlines()
    new_accounts = []

    for i, line in enumerate(lines):
        parts = line.strip().split(',')
        if len(parts) == 9:
            new_accounts.append({
                'original_user': parts[0], 'password': parts[1], 'email': parts[2], 'email_pass': parts[3],
                'expiry': parts[4], 'proxy_host': parts[5], 'proxy_port': parts[6],
                'user_agent': parts[7], 'session': parts[8], 'status': 'pending',
                'new_user': None, 'token_data': None
            })
    if not new_accounts:
        await update.message.reply_text("No se encontraron datos válidos en el archivo.")
        return

    for msg_id in set(messages_to_delete):
        try:
            await context.bot.delete_message(chat_id=chat_id, message_id=msg_id)
        except Exception as e:
            logger.warning(f"No se pudo borrar el mensaje {msg_id}. Error: {e}")

    if is_adding and user_id in context.bot_data:
        user_session = context.bot_data[user_id]
        session_was_finished = user_session['current_index'] >= len(user_session['accounts'])
        user_session['accounts'].extend(new_accounts)

        if not session_was_finished:
            await context.bot.send_message(
                chat_id, text=f"✅ Se han añadido {len(new_accounts)} cuentas a la cola."
            )
        else:
            await display_current_account(update, context, chat_id)
    else:
        context.bot_data[user_id] = {
            'accounts': new_accounts, 'current_index': 0,
            'results': {'live': 0, 'sb': 0, 'proxyerror': 0}, 'last_message_id': None
        }
        await context.bot.send_message(chat_id, text=f"✅ Nueva sesión iniciada con {len(new_accounts)} cuentas.")
        await display_current_account(update, context, chat_id)


async def handle_callback_query(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id
    if user_id not in context.bot_data:
        await query.edit_message_text("No hay datos cargados. Envía /start.")
        return
    user_session = context.bot_data[user_id]
    accounts = user_session['accounts']
    action = query.data.split('_')

    if action[0] == 'status':
        current_account = user_session['accounts'][user_session['current_index']]
        old_status = current_account['status']
        if old_status != 'pending':
            user_session['results'][old_status] -= 1
        status = action[1]
        current_account['status'] = status
        user_session['results'][status] += 1
        user_session['current_index'] += 1
    elif action[0] == 'nav':
        if action[1] == 'next':
            user_session['current_index'] += 1
        elif action[1] == 'back':
            user_session['current_index'] -= 1

    if user_session['current_index'] >= len(accounts):
        await generate_final_report(update, context, update.effective_chat.id)
    else:
        await display_current_account(update, context, update.effective_chat.id)


async def add_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id not in context.bot_data: return
    if not context.args:
        await update.message.reply_text("Uso: /user <nombredeusuario>")
        return
    new_username = " ".join(context.args)
    user_session = context.bot_data[user_id]
    user_session['accounts'][user_session['current_index']]['new_user'] = new_username
    await update.message.delete()
    await display_current_account(update, context, update.effective_chat.id)


async def add_token(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id not in context.bot_data: return
    token_data = update.message.text.split(' ', 1)[1] if ' ' in update.message.text else None
    if not token_data:
        await update.message.reply_text("Uso: /token <pegar los datos del token>")
        return
    user_session = context.bot_data[user_id]
    user_session['accounts'][user_session['current_index']]['token_data'] = token_data
    await update.message.delete()
    await display_current_account(update, context, update.effective_chat.id)


async def summary(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id not in context.bot_data or not context.bot_data[user_id].get('accounts'):
        await update.message.reply_text("No hay datos cargados para mostrar un resumen.")
        return
    accounts = context.bot_data[user_id]['accounts']
    summary_text = "📋 **Resumen de Cuentas**\n\n"
    for i, acc in enumerate(accounts):
        status_emoji = {'live': '✅', 'sb': '🚫', 'proxyerror': '⚠️', 'pending': '⏳'}.get(acc['status'])
        user_display = acc['new_user'] if acc['new_user'] else "Sin asignar"
        summary_text += f"{i + 1}. {status_emoji} **User:** `{user_display}`\n"
    await update.message.reply_text(summary_text, parse_mode=ParseMode.MARKDOWN)


async def clear(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id in context.bot_data:
        del context.bot_data[user_id]
        await update.message.reply_text("✅ Sesión limpiada. Puedes subir un nuevo archivo.")
    else:
        await update.message.reply_text("No hay datos que limpiar.")


# --- 4. EL CEREBRO PRINCIPAL DEL BOT ---
def main():
    if not TOKEN:
        logger.error("¡ERROR! No se encontró el TELEGRAM_TOKEN en las variables de entorno.")
        return

    application = Application.builder().token(TOKEN).post_init(post_init).build()

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("add", add))
    application.add_handler(CommandHandler(["clear", "reset"], clear))
    application.add_handler(CommandHandler("user", add_user))
    application.add_handler(CommandHandler("token", add_token))
    application.add_handler(CommandHandler("summary", summary))
    application.add_handler(MessageHandler(filters.Document.TXT, handle_document))
    application.add_handler(CallbackQueryHandler(handle_callback_query))

    print("✅ Bot iniciado y conectado...")
    print("📋 Comandos registrados en Telegram.")
    application.run_polling()


if __name__ == '__main__':
    main()

