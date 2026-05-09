import json
import requests
import time
import os
from collections import defaultdict
from openai import OpenAI
import config

# ------------------- تنظیمات اولیه -------------------
BOT_TOKEN = config.BOT_TOKEN
ADMIN_ID = config.ADMIN_ID
BASE_URL = f"https://tapi.bale.ai/bot{BOT_TOKEN}/"

# کلاینت OpenAI
ai_client = OpenAI(
    base_url=config.MODEL_BASE_URL,
    api_key=config.MODEL_API_KEY
)

# تاریخچه گفتگو
chat_histories = defaultdict(lambda: [])

# لیست چت‌ها
all_chats = set()

# وضعیت چت کاربران
user_in_chat_mode = {}

# وضعیت خاموش/روشن ربات (پیش‌فرض روشن)
bot_enabled = True

# نام کاربری ربات
bot_username = None
bot_id = None

# پخش همگانی
broadcast_mode = False

# ------------------- توابع کمکی API -------------------
def api_request(method, params=None, files=None):
    url = BASE_URL + method
    try:
        if files:
            response = requests.post(url, data=params, files=files, timeout=30)
        else:
            headers = {'Content-Type': 'application/json'}
            response = requests.post(url, json=params, headers=headers, timeout=30)
        result = response.json()
        if result.get('ok'):
            return result.get('result')
        else:
            print(f"API Error in {method}: {result}")
            return None
    except Exception as e:
        print(f"Request failed: {e}")
        return None

def send_message(chat_id, text, reply_to_message_id=None, reply_markup=None):
    params = {'chat_id': chat_id, 'text': text}
    if reply_to_message_id:
        params['reply_to_message_id'] = reply_to_message_id
    if reply_markup:
        params['reply_markup'] = json.dumps(reply_markup)
    return api_request('sendMessage', params)

def edit_message_text(chat_id, message_id, text):
    params = {'chat_id': chat_id, 'message_id': message_id, 'text': text}
    return api_request('editMessageText', params)

def send_chat_action(chat_id, action):
    return api_request('sendChatAction', {'chat_id': chat_id, 'action': action})

def forward_message(to_chat_id, from_chat_id, message_id):
    """فوروارد کردن پیام (با ذکر منبع اصلی)"""
    params = {
        'chat_id': to_chat_id,
        'from_chat_id': from_chat_id,
        'message_id': message_id
    }
    return api_request('forwardMessage', params)

def get_inline_keyboard(buttons):
    return {'inline_keyboard': [[{'text': text, 'callback_data': data}] for text, data in buttons]}

# ------------------- مدیریت فایل‌ها -------------------
def load_user_states():
    global user_in_chat_mode
    if os.path.exists('user_states.json'):
        with open('user_states.json', 'r') as f:
            data = json.load(f)
            user_in_chat_mode = {int(k): v for k, v in data.items()}
    else:
        user_in_chat_mode = {}

def save_user_states():
    with open('user_states.json', 'w') as f:
        json.dump(user_in_chat_mode, f, indent=2)

def load_bot_state():
    global bot_enabled
    if os.path.exists('bot_state.json'):
        with open('bot_state.json', 'r') as f:
            data = json.load(f)
            bot_enabled = data.get('enabled', True)
    else:
        bot_enabled = True

def save_bot_state():
    with open('bot_state.json', 'w') as f:
        json.dump({'enabled': bot_enabled}, f)

def load_chats():
    global all_chats
    if os.path.exists('chats.txt'):
        with open('chats.txt', 'r') as f:
            for line in f:
                chat_id = line.strip()
                if chat_id:
                    all_chats.add(int(chat_id))

def save_chats():
    with open('chats.txt', 'w') as f:
        for chat_id in all_chats:
            f.write(f"{chat_id}\n")

def add_chat(chat_id):
    if chat_id not in all_chats:
        all_chats.add(chat_id)
        save_chats()

# ------------------- هوش مصنوعی -------------------
def get_ai_response(user_id, user_message):
    history = chat_histories[user_id][-20:]
    messages = history + [{"role": "User", "content": user_message}]
    try:
        response = ai_client.chat.completions.create(
            model=config.MODEL_NAME,
            temperature=0.7,
            max_tokens=500,
            messages=messages
        )
        reply = response.choices[0].message.content
        chat_histories[user_id].append({"role": "user", "content": user_message})
        chat_histories[user_id].append({"role": "assistant", "content": reply})
        return reply
    except Exception as e:
        print(f"AI error: {e}")
        return "⚠️ خطا در ارتباط با هوش مصنوعی. لطفاً بعداً تلاش کنید."

# ------------------- پخش همگانی (فوروارد) -------------------
def broadcast_forward(from_chat_id, message_id):
    success = 0
    fail = 0
    for target_chat in list(all_chats):
        if target_chat == ADMIN_ID:
            continue
        res = forward_message(target_chat, from_chat_id, message_id)
        if res:
            success += 1
        else:
            fail += 1
        time.sleep(0.05)
    return success, fail

# ------------------- راهنما و منوها -------------------
def send_help(chat_id, is_private, user_id):
    """ارسال راهنما. اگر کاربر ادمین باشد، دکمه پنل ادمین هم اضافه می‌شود."""
    if not bot_enabled and user_id != ADMIN_ID:
        # ربات خاموش است و کاربر ادمین نیست
        send_message(chat_id, "⚠️ ربات در حال حاضر به صورت موقت خاموش است. لطفاً بعداً تلاش کنید.")
        return
    
    if is_private:
        text = (
            "🤖 **راهنمای ربات هوشمند**\n\n"
            "✅ در **چت خصوصی**:\n"
            "• برای شروع گفتگو با هوش مصنوعی، دکمه «💬 شروع چت» را بزنید.\n"
            "• پس از آن هر پیامی بفرستید، پاسخ هوشمند دریافت می‌کنید.\n"
            "• برای خروج، دکمه «🚪 خروج از چت» را بزنید.\n\n"
            "🔹 در **گروه یا کانال**:\n"
            "• ربات فقط به پیام‌هایی پاسخ می‌دهد که @{} را داشته باشند یا ریپلای روی پیام ربات باشند.\n"
            "• از من در گروه‌ها با منشن کردن سوال بپرسید."
        ).format(bot_username)
        
        buttons = [("💬 شروع چت", "start_chat")]
        if user_id == ADMIN_ID:
            buttons.append(("👑 پنل ادمین", "admin_menu"))
        reply_markup = get_inline_keyboard(buttons)
    else:
        text = (
            "🤖 **راهنمای ربات در گروه/کانال**\n\n"
            "⚠️ برای دریافت پاسخ از من، باید:\n"
            "• پیام خود را با @{} شروع کنید\n"
            "• یا روی یکی از پیام‌های من ریپلای بزنید.\n\n"
            "مثال: `@{} آب و هوا چطوره؟`"
        ).format(bot_username, bot_username)
        reply_markup = None
    return send_message(chat_id, text, reply_markup=reply_markup)

# ------------------- پردازش پیام‌ها -------------------
def process_message(message):
    global broadcast_mode
    chat = message.get('chat', {})
    chat_id = chat.get('id')
    chat_type = chat.get('type')
    if not chat_id:
        return
    
    add_chat(chat_id)
    
    # ربات به گروه اضافه شد
    if 'new_chat_members' in message:
        for member in message['new_chat_members']:
            if member.get('is_bot') and member.get('id') == bot_id:
                send_message(chat_id, "سلام! به گروه اضافه شدم. برای دریافت پاسخ، مرا منشن کنید یا روی پیامم ریپلای بزنید.")
                add_chat(chat_id)
        return
    
    text = message.get('text')
    if not text:
        return
    
    from_user = message.get('from', {})
    user_id = from_user.get('id')
    is_admin = (user_id == ADMIN_ID)
    message_id = message['message_id']
    
    lower_text = text.lower().strip()
    # دستور /start یا "هوشا"
    if text == '/start' or lower_text == 'هوشا':
        send_help(chat_id, chat_type == 'private', user_id)
        return
    
    # پخش همگانی (فقط ادمین)
    if broadcast_mode and is_admin:
        success, fail = broadcast_forward(chat_id, message_id)
        send_message(chat_id, f"📢 فوروارد همگانی انجام شد:\n✅ موفق: {success}\n❌ ناموفق: {fail}")
        broadcast_mode = False
        return
    
    # اگر ربات خاموش است (و کاربر ادمین نیست) => هیچ پاسخی نده جز پیام خاموشی در صورت منشن/ریپلای
    if not bot_enabled and user_id != ADMIN_ID:
        # بررسی: آیا اصلاً باید پاسخ دهد؟ (منشن یا ریپلای در گروه یا حالت چت خصوصی)
        should_check = False
        if chat_type == 'private':
            if user_in_chat_mode.get(user_id, False):
                should_check = True
        else:
            if bot_username and f"@{bot_username}" in text:
                should_check = True
            elif message.get('reply_to_message') and message['reply_to_message'].get('from', {}).get('id') == bot_id:
                should_check = True
        if should_check:
            send_message(chat_id, "⚠️ ربات در حال حاضر به صورت موقت خاموش است. لطفاً بعداً تلاش کنید.", reply_to_message_id=message_id)
        return
    
    # تشخیص اینکه باید به AI پاسخ دهد یا نه (ربات روشن است یا کاربر ادمین)
    should_reply = False
    if chat_type == 'private':
        if user_in_chat_mode.get(user_id, False):
            should_reply = True
    else:
        if bot_username and f"@{bot_username}" in text:
            should_reply = True
        elif message.get('reply_to_message') and message['reply_to_message'].get('from', {}).get('id') == bot_id:
            should_reply = True
    
    if not should_reply:
        return
    
    # پاسخ هوشمند
    thinking = send_message(chat_id, "🧠 هوش مصنوعی در حال تفکر...", reply_to_message_id=message_id)
    if not thinking:
        return
    thinking_id = thinking['message_id']
    
    reply_text = get_ai_response(user_id, text)
    edit_message_text(chat_id, thinking_id, reply_text)

# ------------------- پردازش کالبک -------------------
def process_callback(callback_query):
    global broadcast_mode, bot_enabled
    data = callback_query.get('data')
    from_user = callback_query.get('from', {})
    user_id = from_user.get('id')
    message = callback_query.get('message', {})
    chat_id = message.get('chat', {}).get('id')
    callback_id = callback_query['id']
    
    api_request('answerCallbackQuery', {'callback_query_id': callback_id})
    
    # دکمه‌های عمومی
def process_callback(callback_query):
    global broadcast_mode, bot_enabled
    data = callback_query.get('data')
    from_user = callback_query.get('from', {})
    user_id = from_user.get('id')
    message = callback_query.get('message', {})
    chat_id = message.get('chat', {}).get('id')
    callback_id = callback_query['id']
    
    api_request('answerCallbackQuery', {'callback_query_id': callback_id})
    
    if data == 'start_chat':
        if not bot_enabled and user_id != ADMIN_ID:
            send_message(chat_id, "⚠️ ربات خاموش است، امکان شروع چت وجود ندارد.")
            return
        user_in_chat_mode[user_id] = True
        save_user_states()
        send_message(chat_id, "✅ حالت گفتگو با هوش مصنوعی فعال شد.\nبرای خروج، دکمه زیر را بزنید.",
                     reply_markup=get_inline_keyboard([("🚪 خروج از چت", "exit_chat")]))
        return
    
    elif data == 'exit_chat':
        user_in_chat_mode[user_id] = False
        save_user_states()
        # نمایش مجدد راهنما (همان پیام start)
        send_help(chat_id, is_private=True, user_id=user_id)
        return
    
    # ... سایر بخش‌ها (ادمین و ...)
        return
#    elif data == 'exit_chat':
#        user_in_chat_mode[user_id] = False
#        save_user_states()
#        send_message(chat_id, "🚪 از حالت گفتگو خارج شدید.",
#                     reply_markup=get_inline_keyboard([("بازکش", "start_chat")]))
#        return
    
    # پنل ادمین (قابل دسترسی حتی اگر ربات خاموش باشد)
    if user_id != ADMIN_ID:
        send_message(chat_id, "❌ شما دسترسی ندارید.")
        return
    
    if data == 'admin_menu':
        send_message(chat_id, "👑 **پنل مدیریت**", reply_markup=get_inline_keyboard([
            ("📢 پخش همگانی (فوروارد)", "admin_broadcast"),
            ("📊 آمار", "admin_stats"),
            ("🔌 خاموش/روشن کردن ربات", "admin_toggle"),
            ("💾 ذخیره اطلاعات", "admin_save"),
            ("🔙 بازگشت", "start_chat")
        ]))
    elif data == 'admin_broadcast':
        broadcast_mode = True
        send_message(chat_id, "📢 حالت پخش همگانی فعال شد.\nلطفاً پیام مورد نظر را ارسال کنید تا برای همه چت‌ها **فوروارد** شود.")
    elif data == 'admin_stats':
        send_message(chat_id, f"📊 **آمار**\nتعداد چت‌های عضو: {len(all_chats)}\nکاربران در حالت چت: {sum(user_in_chat_mode.values())}\nوضعیت ربات: {'روشن' if bot_enabled else 'خاموش'}")
    elif data == 'admin_toggle':
        bot_enabled = not bot_enabled
        save_bot_state()
        status_text = "روشن" if bot_enabled else "خاموش"
        send_message(chat_id, f"🔌 ربات {status_text} شد.")
    elif data == 'admin_save':
        save_chats()
        save_user_states()
        send_message(chat_id, "✅ اطلاعات ذخیره شد.")
    elif data == 'start_chat':
        # اگر ادمین از پنل بازگشت بخواهد
        send_help(chat_id, True, user_id)

# ------------------- حلقه اصلی -------------------
def main():
    global bot_id, bot_username
    bot_info = api_request('getMe')
    if not bot_info:
        print("❌ خطا در اتصال به API بله")
        return
    bot_id = bot_info['id']
    bot_username = bot_info['username']
    print(f"✅ ربات {bot_info['first_name']} (@{bot_username}) شروع به کار کرد.")
    
    load_chats()
    load_user_states()
    load_bot_state()
    print(f"وضعیت ربات: {'روشن' if bot_enabled else 'خاموش'}")
    print(f"تعداد چت‌ها: {len(all_chats)}")
    
    last_update_id = 0
    while True:
        try:
            params = {'offset': last_update_id + 1, 'timeout': 30, 'limit': 100}
            updates = api_request('getUpdates', params)
            if not updates:
                continue
            for update in updates:
                if update['update_id'] > last_update_id:
                    last_update_id = update['update_id']
                if 'callback_query' in update:
                    process_callback(update['callback_query'])
                elif 'message' in update:
                    process_message(update['message'])
        except KeyboardInterrupt:
            print("\n🛑 توقف ربات")
            save_user_states()
            save_chats()
            save_bot_state()
            break
        except Exception as e:
            print(f"⚠️ خطا: {e}")
            time.sleep(5)

if __name__ == "__main__":
    main()