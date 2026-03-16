import telebot
import sqlite3
import time
from telebot import types
from bakong_khqr import KHQR

# ================= CONFIGURATION =================
TOKEN = "8580570797:AAHkwZwKPi2V40-1Nfs_1ajXL-dRCIJwvw0"
ADMIN_ID = 5169380878
BAKONG_TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJkYXRhIjp7ImlkIjoiZDE0ZDAwOTJmNzI5NDk3YSJ9LCJpYXQiOjE3NzE3MTI0NDUsImV4cCI6MTc3OTQ4ODQ0NX0.YjTPMjrXEETs1p2luFE3FHHg6K-VjPi6Be_3NNP-ifY"
BAKONG_ACCOUNT = "dara_mao@bkrt" # Your Bakong ID
# =================================================

bot = telebot.TeleBot(TOKEN)
khqr = KHQR(BAKONG_TOKEN)

# --- Database Core ---
def db_execute(query, params=(), fetchone=False, commit=False):
    conn = sqlite3.connect('topup_system.db')
    cursor = conn.cursor()
    cursor.execute(query, params)
    if commit: conn.commit()
    res = cursor.fetchone() if fetchone else cursor.fetchall()
    conn.close()
    return res

def init_db():
    db_execute("CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, balance REAL DEFAULT 0.0)", commit=True)
    db_execute("CREATE TABLE IF NOT EXISTS products (id INTEGER PRIMARY KEY AUTOINCREMENT, game TEXT, name TEXT, price REAL)", commit=True)
    db_execute("CREATE TABLE IF NOT EXISTS sales (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, product TEXT, price REAL, date TEXT)", commit=True)
    
    # Default Product Setup
    if not db_execute("SELECT * FROM products LIMIT 1"):
        items = [
            ('Free Fire', '100 Diamonds', 1.00), ('Free Fire', '530 Diamonds', 5.00),
            ('Mobile Legends', '86 Diamonds', 1.50), ('Mobile Legends', '257 Diamonds', 5.00)
        ]
        conn = sqlite3.connect('topup_system.db')
        conn.executemany("INSERT INTO products (game, name, price) VALUES (?, ?, ?)", items)
        conn.commit()
        conn.close()

# --- Admin Panel ---
@bot.message_handler(commands=['admin'])
def admin_panel(message):
    if message.from_user.id != ADMIN_ID: return
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("📊 Stats", callback_data="adm_stats"),
        types.InlineKeyboardButton("📦 Products", callback_data="adm_prods"),
        types.InlineKeyboardButton("📢 Broadcast", callback_data="adm_bc")
    )
    bot.send_message(message.chat.id, "🛠 **Admin Control Center**", parse_mode="Markdown", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_"))
def admin_callback(call):
    if call.data == "adm_stats":
        users = len(db_execute("SELECT id FROM users"))
        sales = db_execute("SELECT SUM(price) FROM sales", fetchone=True)[0] or 0
        bot.send_message(call.message.chat.id, f"📈 **Bot Stats**\nUsers: `{users}`\nRevenue: `${sales:.2f}`", parse_mode="Markdown")
    elif call.data == "adm_prods":
        prods = db_execute("SELECT id, name, price FROM products")
        msg = "🛒 **Inventory:**\n" + "\n".join([f"ID:{p[0]} | {p[1]} (${p[2]})" for p in prods])
        bot.send_message(call.message.chat.id, msg)

# --- User UI ---
def main_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add("💎 Free Fire", "⚔️ Mobile Legends")
    markup.add("💰 Wallet", "➕ Add Funds")
    return markup

@bot.message_handler(commands=['start'])
def start(message):
    init_db()
    db_execute("INSERT OR IGNORE INTO users (id, balance) VALUES (?, 0)", (message.from_user.id,), commit=True)
    bot.send_message(message.chat.id, "👋 **KiraShop Online**\nSelect a game to top up.", parse_mode="Markdown", reply_markup=main_menu())

@bot.message_handler(func=lambda m: m.text == "💰 Wallet")
def wallet(message):
    bal = db_execute("SELECT balance FROM users WHERE id = ?", (message.from_user.id,), fetchone=True)[0]
    bot.send_message(message.chat.id, f"💳 Balance: **${bal:.2f}**", parse_mode="Markdown")

@bot.message_handler(func=lambda m: m.text == "➕ Add Funds")
def add_funds(message):
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("Deposit $1.00", callback_data="pay_1"), 
               types.InlineKeyboardButton("Deposit $5.00", callback_data="pay_5"))
    bot.send_message(message.chat.id, "Select amount to add:", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("pay_"))
def create_payment(call):
    amt = float(call.data.split("_")[1])
    qr = khqr.create_qr(bank_account=BAKONG_ACCOUNT, merchant_name='KiraShop', amount=amt, currency='USD')
    md5 = khqr.generate_md5(qr)
    link = khqr.generate_deeplink(qr, appName="KiraShop")
    
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("📱 Open Bakong", url=link))
    markup.add(types.InlineKeyboardButton("✅ Verify Payment", callback_data=f"chk_{md5}_{amt}"))
    bot.edit_message_text(f"💳 Pay **${amt:.2f}** via Bakong KHQR.", call.message.chat.id, call.message.message_id, reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("chk_"))
def verify(call):
    _, md5, amt = call.data.split("_")
    if khqr.check_payment(md5) == "PAID":
        db_execute("UPDATE users SET balance = balance + ? WHERE id = ?", (float(amt), call.from_user.id), commit=True)
        bot.edit_message_text("✅ **Funds Added Successfully!**", call.message.chat.id, call.message.message_id, parse_mode="Markdown")
        bot.send_message(ADMIN_ID, f"💰 **Deposit**: {call.from_user.id} added ${amt}")
    else:
        bot.answer_callback_query(call.id, "❌ Not paid yet.", show_alert=True)

@bot.message_handler(func=lambda m: m.text in ["💎 Free Fire", "⚔️ Mobile Legends"])
def show_items(message):
    game = "Free Fire" if "Free Fire" in message.text else "Mobile Legends"
    prods = db_execute("SELECT id, name, price FROM products WHERE game = ?", (game,))
    markup = types.InlineKeyboardMarkup()
    for p in prods:
        markup.add(types.InlineKeyboardButton(f"{p[1]} - ${p[2]}", callback_data=f"buy_{p[0]}"))
    bot.send_message(message.chat.id, f"🛒 **{game} Packages:**", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("buy_"))
def buy(call):
    pid = call.data.split("_")[1]
    p = db_execute("SELECT name, price FROM products WHERE id = ?", (pid,), fetchone=True)
    bal = db_execute("SELECT balance FROM users WHERE id = ?", (call.from_user.id,), fetchone=True)[0]

    if bal >= p[1]:
        db_execute("UPDATE users SET balance = balance - ? WHERE id = ?", (p[1], call.from_user.id), commit=True)
        db_execute("INSERT INTO sales (user_id, product, price, date) VALUES (?, ?, ?, ?)", 
                   (call.from_user.id, p[0], p[1], time.strftime("%Y-%m-%d")), commit=True)
        bot.send_message(call.message.chat.id, "✅ **Success!** Admin will process your diamonds.")
        bot.send_message(ADMIN_ID, f"🚨 **New Order**: {call.from_user.id} bought {p[0]}")
    else:
        bot.answer_callback_query(call.id, "❌ Insufficient Balance", show_alert=True)

if __name__ == "__main__":
    init_db()
    bot.infinity_polling()
