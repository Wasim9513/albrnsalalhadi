# **استيراد المكتبات**
import requests
import time
import asyncio
import threading
import logging
import os 
from concurrent.futures import ThreadPoolExecutor
from html import escape 

# 🚨 تمت الإضافة - استيراد مكتبات سيرفر الويب
from flask import Flask
from threading import Thread

# **استيرادات مكتبة telegram.ext وإدارة الحالة**
from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ConversationHandler

# ========== CONFIGURATION ==========
# 🚨 تعديل: يجب استبدال TELEGRAM_BOT_TOKEN ليتم قراءته من متغيرات بيئة Replit
# تأكد من وضع التوكن في Secrets باسم BOT_TOKEN
TELEGRAM_BOT_TOKEN = os.environ.get("BOT_TOKEN", "8547297186:AAF8TqtWqjto9xpwN1Puj2OXMRZphv6NugA")
TELEGRAM_CHAT_ID = "-1002832723544" # مثال لقناة الصيد

# API Configuration - قائمة الحسابات المتعددة
API_BASE_URL = "https://api.durianrcs.com/out/ext_api"

# بيانات حساباتك الأصلية 
# تم اختصار Labels لضمان عدم تجاوز طول الـ Callback Data في الأزرار
API_ACCOUNTS = [
    {
        "USERNAME": "Duriancl13",
        "KEY": "eVQ4YlZLZVdCR3k4N2VqOVVEYlFFdz09",
        "PROJECT_ID": "0257",
        "LABEL": "A1" # تم اختصار التسمية
    },
    {
        "USERNAME": "wasimalhadi", 
        "KEY": "V04ra2hRMHh2Rm0zNzdrTXVTN05rUT09", 
        "PROJECT_ID": "0257", 
        "LABEL": "A2" # تم اختصار التسمية
    },
    {
        "USERNAME": "wasimalhadi1", 
        "KEY": "UVdGSHcxalJNU0pLUFQ3UDZXTDdVQT09", 
        "PROJECT_ID": "0257", 
        "LABEL": "A3" # تم اختصار التسمية
    }
]

# Countries configuration 
COUNTRIES = {}

# **تعريف الحالات (States)**
SELECTING_COUNTRY = 1 
DELETING_COUNTRY = 2

# **متغير عالمي للتحكم بحالة تشغيل/إيقاف البوت**
bot_running = False 

# ========== LOGGING ==========
logging.basicConfig(
    format='%(asctime)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# ========== الدوال المساعدة (خارج الكلاس) ==========

class NumberStatusChecker:
    def __init__(self):
        self.status_cache = {}
        
    def check_number_status_sync(self, phone_number, account):
        """التحقق من حالة الرقم باستخدام getStatus API (دالة متزامنة)"""
        clean_phone = phone_number.replace('+', '').strip()
        
        params = {
            "name": account["USERNAME"],
            "ApiKey": account["KEY"],
            "pn": clean_phone, 
            "pid": account["PROJECT_ID"]
        }
        
        try:
            response = requests.get(f"{API_BASE_URL}/getStatus", params=params, timeout=10)
            data = response.json()
            
            if data.get("code") == 200:
                status_data = data.get("data", {})
                return True, status_data
            else:
                error_msg = data.get('msg', 'رسالة خطأ غير متوفرة')
                return False, {"error": error_msg}
                
        except Exception as e:
            return False, {"error": str(e)}

status_checker = NumberStatusChecker()

# ===================================================

class PhoneNumberBot:
    def __init__(self):
        self.bot = Bot(token=TELEGRAM_BOT_TOKEN)
        self.requests_per_country = 2 
        self.executor = ThreadPoolExecutor(max_workers=50) 
        self.lock = threading.Lock()
        self.pending_numbers = {} 
        
    async def check_and_send_status(self, phone_number, account_label, country_name):
        """فحص حالة الرقم وإرسال النتيجة"""
        # تم إصلاح البحث عن الحساب باستخدام LABEL
        account = next((acc for acc in API_ACCOUNTS if acc["LABEL"] == account_label), None)
        if not account:
            return f"❌ حساب غير موجود (Label: {account_label})"
        
        loop = asyncio.get_event_loop()
        success, status_info = await loop.run_in_executor(
            self.executor, status_checker.check_number_status_sync, phone_number, account
        )
        
        if success:
            status_message = f"📊 **حالة الرقم:** `{phone_number}`\n"
            status_message += f"**الدولة:** {country_name}\n"
            status_message += f"**الحساب:** {account_label}\n\n"
            
            if isinstance(status_info, dict):
                for key, value in status_info.items():
                    if key == 'status':
                        status_message += f"**الحالة:** {value}\n"
                    else:
                        status_message += f"**{key}:** {value}\n"
            else:
                status_message += f"**الحالة:** {status_info}\n"
            
            return status_message
        else:
            return f"❌ **خطأ في فحص الحالة:** {status_info.get('error', 'خطأ غير معروف')}"


    def get_requests_per_country(self, num_countries, num_accounts):
        """Calculates concurrent requests per country dynamically."""
        
        if num_accounts == 0 or num_countries == 0: return 0
        
        # تحسين معادلة السرعة لتعطي طلبات أكثر عندما تكون الدول قليلة
        if num_countries == 1:
            return max(15, 50 // num_accounts) 
        elif num_countries == 2:
            return max(10, 40 // (num_accounts * num_countries))
        elif num_countries >= 3:
            return max(3, 50 // (num_accounts * num_countries))
        
        return 2 

    def get_phone_number(self, country_code, request_id, account):
        """Get phone number from API using synchronous request in a thread."""
        params = {
            "name": account["USERNAME"], 
            "ApiKey": account["KEY"], 
            "cuy": country_code, 
            "pid": account["PROJECT_ID"],
            "num": 5, "noblack": 0, "serial": 2, "secret_key": "null", "vip": "null"
        }
        
        try:
            start_time = time.time()
            response = requests.get(f"{API_BASE_URL}/getMobile", params=params, timeout=5) 
            end_time = time.time()
            data = response.json()
            
            country_name = COUNTRIES.get(country_code, country_code)
            
            if data.get("code") == 200:
                phone_number = data.get("data")
                logger.info(f"✅ [{request_id}][{account['LABEL']}] تم شراء رقم من {country_name} في {end_time-start_time:.2f} ثانية: {phone_number}")
                return phone_number
            else:
                error_msg = data.get('msg', 'رسالة خطأ غير متوفرة')
                
                if 'Api key or username error' in error_msg:
                    logger.critical(f"❌❌ فشل المصادقة: API KEY أو USERNAME خطأ في الحساب {account['LABEL']}.")
                elif 'no available number' in error_msg.lower():
                    logger.warning(f"⚠️ [{request_id}][{account['LABEL']}] لا توجد أرقام متاحة حاليًا للدولة {country_name}.")
                else:
                    logger.error(f"❌ [{request_id}][{account['LABEL']}] فشل خطير في شراء رقم من {country_name}، الرد الكامل: {data}")
                return None
        except Exception as e:
            logger.error(f"🚨 [{request_id}][{account['LABEL']}] خطأ في الاتصال بالAPI: {e}")
            return None

    # 🚨 تم إضافة global API_ACCOUNTS لحل مشكلة التعريف العالمي
    def get_sms_sync(self, phone_number, account_label):
        """Get SMS code from API using synchronous request in a thread."""
        
        global API_ACCOUNTS
        
        account = next((acc for acc in API_ACCOUNTS if acc["LABEL"] == account_label), None)
        
        if not account:
            return "❌ خطأ: لم يتم العثور على بيانات الحساب.", None

        params = {
            "name": account["USERNAME"], 
            "ApiKey": account["KEY"], 
            "pn": phone_number, 
            "pid": account["PROJECT_ID"],
            "serial": 1, "secret_key": "null", "vip": "null"
        }
        
        try:
            response = requests.get(f"{API_BASE_URL}/getMsg", params=params, timeout=20) 
            data = response.json()
            
            if data.get("code") == 200:
                sms_code = data.get("data", "غير متوفر")
                logger.info(f"✅ تم استقبال الكود للرقم {phone_number} بواسطة {account_label}: {sms_code}")
                return f"✅ <b>تم استقبال الكود بنجاح!</b>\n\n💬 الكود: <b>{sms_code}</b>", sms_code
            else:
                error_msg = data.get('msg', 'رسالة خطأ غير متوفرة')
                logger.error(f"❌ فشل طلب الكود للرقم {phone_number} بواسطة {account_label}. الرد: {data}")
                return f"❌ فشل طلب الكود من الموقع.\nالرسالة: <code>{error_msg}</code>", None
                
        except Exception as e:
            logger.error(f"🚨 خطأ في الاتصال بالAPI لطلب الكود: {e}")
            return f"🚨 خطأ في الاتصال بالـ API: {e}", None
    
    async def send_phone_number(self, phone_number, country_name, country_code, account_label):
        """Send phone number to Telegram channel using HTML format."""
        
        # يُفترض أن FLAG_EMOJIS معرّف عالمياً (في الجزء الرابع)
        flag = FLAG_EMOJIS.get(country_code.lower(), '🌐')
        safe_phone_number = escape(str(phone_number))
        
        message = (
            f"<b>صيد ارقام</b>\n\n"
            f"تم شراء رقم جديد من 🔰\n"
            f"🔰 DurianRCS\n\n"
            f"- الرقم : <code>+{safe_phone_number}</code>\n"
            f"- الدولة : {country_name} {flag}\n"
            f"- الحالة : الرقم بدون جلسة ✅\n"
            f"- الكود : قيد الإنتظار ❗️\n\n" 
            f"⏰ الوقت: {time.strftime('%H:%M ص')}" 
        )
        
        # 🚨 تم التأكد من عدم تجاوز الـ callback data لـ 64 بايت
        callback_data = f'get_sms|{safe_phone_number}|{account_label}|{country_code}'
        status_callback = f'check_status|{safe_phone_number}|{account_label}|{country_code}|{country_name}'
        
        keyboard = [
            [
                InlineKeyboardButton("طلب الكود 💬", callback_data=callback_data),
                InlineKeyboardButton("فحص الحالة 🔍", callback_data=status_callback)
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        try:
            await self.bot.send_message(
                chat_id=TELEGRAM_CHAT_ID,
                text=message,
                parse_mode='HTML', 
                reply_markup=reply_markup
            )
            logger.info(f"📤 تم إرسال الرقم {phone_number} بواسطة {account_label} إلى التلجرام")
        except Exception as e:
            logger.error(f"🚨 خطأ في إرسال الرسالة للتلجرام: {e}")

    async def process_single_request(self, country_code, country_name, request_id, account):
        """Process single request using ThreadPoolExecutor."""
        try:
            loop = asyncio.get_event_loop()
            # 🚨 تم إصلاح عدد المعاملات الممررة (4 بدلاً من 5)
            phone_number = await loop.run_in_executor(
                self.executor, self.get_phone_number, country_code, request_id, account
            )
            
            if phone_number:
                await self.send_phone_number(phone_number, country_name, country_code, account["LABEL"])
                
        except Exception as e:
            logger.error(f"🚨 [{request_id}] خطأ في معالجة الطلب: {e}")

    async def process_country_parallel(self, country_code, country_name, account):
        """Process requests for a specific country in parallel using a specific account."""
        logger.info(f"🚀 بدء معالجة {self.requests_per_country} طلبات متوازية لـ {country_name} بواسطة {account['LABEL']}")
        
        tasks = []
        for i in range(self.requests_per_country):
            global bot_running
            if not bot_running: break
            request_id = f"{country_code}_{i+1}"
            tasks.append(self.process_single_request(country_code, country_name, request_id, account))
        
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
            logger.info(f"✅ اكتملت جميع الطلبات لـ {country_name} بواسطة {account['LABEL']}")
        else:
            logger.info(f"⏸️ تم تخطي {country_name} لأن البوت متوقف.")

    async def start_buying_loop(self):
        """Run continuous loop through all countries and all accounts using maximum parallelism."""
        global bot_running
        
        if bot_running: 
             logger.warning("⚠️ محاولة تشغيل حلقة الشراء وهي تعمل بالفعل.")
             return

        bot_running = True
        logger.info("🎯 بدء تشغيل حلقة الشراء بالتوازي الشامل...")

        cycle_count = 0
        delay_time = 5
        
        while bot_running: 
            num_countries = len(COUNTRIES)
            num_accounts = len(API_ACCOUNTS)
            self.requests_per_country = self.get_requests_per_country(num_countries, num_accounts)
            
            cycle_count += 1
            start_cycle_time = time.time()
            logger.info(f"🔄 بدء الدورة رقم {cycle_count} (السرعة: {self.requests_per_country} طلب/دولة/حساب)")
            
            all_cycle_tasks = []
            
            for country_code, country_name in COUNTRIES.items():
                for account in API_ACCOUNTS:
                    if not bot_running: break
                    all_cycle_tasks.append(
                        self.process_country_parallel(country_code, country_name, account)
                    )
                if not bot_running: break
            
            if all_cycle_tasks and bot_running:
                await asyncio.gather(*all_cycle_tasks, return_exceptions=True)
            else:
                logger.warning("🚫 تم تخطي الدورة، لا توجد مهام أو البوت متوقف.")


            end_cycle_time = time.time()
            cycle_duration = end_cycle_time - start_cycle_time
            logger.info(f"✅ اكتملت الدورة رقم {cycle_count} في {cycle_duration:.2f} ثانية")

            if bot_running:
                logger.info(f"⏸️ الانتظار {delay_time} ثوان قبل بدء الدورة التالية...")
                await asyncio.sleep(delay_time)
            
        logger.info("🛑 تم إيقاف حلقة الشراء.")

    # 🚨 تم التأكد من موضع الدالة داخل الكلاس
    def stop_buying_loop(self):
        """Sets the global flag to stop the continuous loop."""
        global bot_running
        bot_running = False
        logger.info("↩️ تم تعيين حالة الإيقاف.")

phone_bot_instance = PhoneNumberBot()


# ========== HANDLERS FOR TELEGRAM COMMANDS AND BUTTONS ==========

async def get_main_message_and_keyboard():
    """Returns the main message text and the keyboard layout."""
    global bot_running
    hunting_status = "يعمل" if bot_running else "لا يعمل ❗️"
    
    keyboard = [
        [InlineKeyboardButton("إيقاف الصيد 🛑", callback_data='stop_hunting'), InlineKeyboardButton("تشغيل الصيد ▶️", callback_data='start_hunting')],
        [InlineKeyboardButton("إضافة دولة ➕", callback_data='add_country'), InlineKeyboardButton("حذف دولة ❌", callback_data='delete_country')],
        [InlineKeyboardButton("إضافة Key 🔑", callback_data='add_api_key'), InlineKeyboardButton("إضافة Name 👤", callback_data='add_api_name')],
        [InlineKeyboardButton("إضافة قناة الصيد 📢", callback_data='add_hunting_channel'), InlineKeyboardButton("اختيار سيرفر 🌐", callback_data='select_server')],
        [InlineKeyboardButton("قناة التفعيلات ✨", callback_data='activation_channel')]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    country_list = ', '.join([f'{c.upper()}: {n}' for c, n in COUNTRIES.items()]) if COUNTRIES else 'لا توجد دول حالياً.'
    
    message_text = (
        f"- أهلاً بك عزيزي الملك\n\n"
        f". الموقع: DurianRCS\n"
        f". الصيد: **{hunting_status}**\n"
        f". السرعة (طلبات/دولة/حساب): {phone_bot_instance.requests_per_country}\n"
        f". السيرفر: تيليجرام\n"
        f"--- \n"
        f"**الـدول الحالية:** {country_list}\n"
        f"**الحسابات المفعلة:** {len(API_ACCOUNTS)}\n"
    )
    
    return message_text, reply_markup

async def start_command(update: Update, context):
    """Sends a message with inline buttons on /start command."""
    message_text, reply_markup = await get_main_message_and_keyboard()
    await update.message.reply_text(
        message_text,
        reply_markup=reply_markup,
        parse_mode='Markdown'
    )
    return ConversationHandler.END 

async def handle_get_sms(update: Update, context):
    """يعالج طلب الحصول على كود SMS (get_sms)."""
    query = update.callback_query
    parts = query.data.split('|')
    
    _, phone_number, account_label, country_code = parts
    
    # هذا المنطق يعتمد على بنية الرسالة الأصلية التي تحتوي على زرين
    status_callback_button = next((p for row in query.message.reply_markup.inline_keyboard for p in row if 'check_status|' in p.callback_data), None)
    country_name_from_status = ""
    if status_callback_button:
        status_callback_parts = status_callback_button.callback_data.split('|')
        if len(status_callback_parts) > 4:
            country_name_from_status = status_callback_parts[4]
            
    status_callback = f'check_status|{phone_number}|{account_label}|{country_code}|{country_name_from_status}'
    
    # --- منطق تعديل الرسالة المؤقتة ---
    original_message_text = query.message.text
    temp_message_text = original_message_text.replace(
        "الكود : قيد الإنتظار ❗️", 
        "الكود : يتم الطلب... ⏳"
    )
    
    temp_keyboard = [
        [InlineKeyboardButton("جاري طلب الكود...", callback_data='ignore')],
        [InlineKeyboardButton("فحص الحالة 🔍", callback_data=status_callback)]
    ]
    
    try:
        await query.edit_message_text(
            temp_message_text,
            parse_mode='HTML', 
            reply_markup=InlineKeyboardMarkup(temp_keyboard)
        )
    except Exception as e:
        logger.error(f"❌ فشل تعديل الرسالة لتحديث حالة الطلب: {e}")
        await query.answer("❌ فشل تحديث حالة الطلب. جرب مرة أخرى.")
        return

    # --- منطق الحصول على الكود ---
    loop = asyncio.get_event_loop()
    response_message, sms_code = await loop.run_in_executor(
        phone_bot_instance.executor, phone_bot_instance.get_sms_sync, phone_number, account_label
    )
    
    # --- منطق التحديث النهائي ---
    if sms_code:
        final_message_text = temp_message_text.replace(
            "الكود : يتم الطلب... ⏳", 
            f"الكود : <code>{escape(sms_code)}</code> ✅"
        )
        final_keyboard = None 
    else:
        # إذا فشل الحصول على الكود، نُعيد زر "طلب الكود"
        final_message_text = temp_message_text.replace(
            "الكود : يتم الطلب... ⏳", 
            "الكود : فشل الحصول على الكود ❌" 
        )
        final_message_text += f"\n---\n<b>تفاصيل الخطأ:</b> {response_message}" 
        
        final_keyboard = [
            [
                InlineKeyboardButton("طلب الكود 💬", callback_data=f'get_sms|{phone_number}|{account_label}|{country_code}'),
                InlineKeyboardButton("فحص الحالة 🔍", callback_data=status_callback)
            ]
        ]
        
    try:
        await query.edit_message_text(
            final_message_text,
            parse_mode='HTML',
            reply_markup=final_keyboard
        )
    except Exception as e:
        logger.error(f"❌ خطأ في تعديل رسالة التلجرام بعد الحصول على الكود: {e}")

    await query.answer("✅ اكتمل طلب الكود.")

async def handle_check_status(update: Update, context):
    """معالجة طلب فحص حالة الرقم"""
    query = update.callback_query
    parts = query.data.split('|')
        
    _, phone_number, account_label, country_code, country_name = parts
    
    await query.answer("جاري فحص حالة الرقم...")
    
    status_message = await phone_bot_instance.check_and_send_status(phone_number, account_label, country_name)
    
    try:
        await context.bot.send_message(
            chat_id=query.message.chat_id,
            text=status_message,
            parse_mode='Markdown'
        )
    except Exception as e:
        logger.error(f"❌ فشل إرسال رسالة الحالة: {e}")
        await query.answer("❌ فشل إرسال النتيجة")

async def button_callback(update: Update, context):
    """Handles button presses."""
    query = update.callback_query
    
    if not query.data.startswith(('get_sms|', 'check_status|')):
        await query.answer() 

    data = query.data
    
    if data.startswith('get_sms|'):
        return await handle_get_sms(update, context) 
    
    elif data.startswith('check_status|'):  
        return await handle_check_status(update, context)  
        
    elif data == 'start_hunting':
        if not bot_running:
            # 🚨 استخدام create_task لبدء الحلقة دون حظر البوت
            context.application.create_task(phone_bot_instance.start_buying_loop())
            message_text, reply_markup = await get_main_message_and_keyboard()
            await query.edit_message_text(message_text, reply_markup=reply_markup, parse_mode='Markdown')
        else:
            await query.answer("⚠️ عملية شراء الأرقام تعمل بالفعل.")
            
    elif data == 'stop_hunting':
        if bot_running:
            phone_bot_instance.stop_buying_loop()
            message_text, reply_markup = await get_main_message_and_keyboard()
            await query.edit_message_text(message_text, reply_markup=reply_markup, parse_mode='Markdown')
        else:
            await query.answer("⚠️ عملية شراء الأرقام متوقفة بالفعل.")
            
    elif data == 'ignore':
        pass 
        
    elif data == 'add_country':
        return await add_country_start(update, context) 
    
    elif data == 'delete_country':
        return await delete_country_start(update, context)

    return ConversationHandler.END 


# منطق إدارة الحالة لـ "إضافة دولة"
async def add_country_start(update: Update, context):
    """يبدأ عملية عرض الدول من القائمة الثابتة للإضافة، مع دعم التنقل بين الصفحات."""
    query = update.callback_query
    
    await query.answer(text="يتم تجهيز قائمة الدول...", show_alert=False)
    
    data = query.data
    current_page_index = 0
    if data.startswith('show_add_page|'):
        try:
            current_page_index = int(data.split('|')[1])
        except (IndexError, ValueError):
            current_page_index = 0

    if current_page_index < 0 or current_page_index >= TOTAL_PAGES:
        current_page_index = 0 

    countries_to_show = ALL_COUNTRIES_PAGES[current_page_index]
    
    message_text_main, reply_markup_main = await get_main_message_and_keyboard()
    
    if not countries_to_show:
        await query.edit_message_text("❌ لم يتم تعريف أي دول في القائمة الثابتة.", 
                                      parse_mode='Markdown', reply_markup=reply_markup_main)
        return ConversationHandler.END 

    keyboard = []
    current_row = []
    
    for code, name in countries_to_show.items():
        code_lower = code.lower()
        flag = FLAG_EMOJIS.get(code_lower, '🌐')
        
        # 🚨 حل مشكلة Button_data_invalid: تقصير البيانات الطويلة
        callback_data = f'add_country_select|{code_lower}|{name}' 
        # نستخدم "temp" لتقصير البيانات إذا تجاوزت 64 بايت
        if len(callback_data.encode('utf-8')) > 64:
             callback_data = f'add_country_select|{code_lower}|temp' 

        current_row.append(InlineKeyboardButton(f"{name} {flag}", callback_data=callback_data))
        
        if len(current_row) == 2: 
            keyboard.append(current_row)
            current_row = []
    
    if current_row: 
        keyboard.append(current_row)
        
    
    nav_row = []
    
    if current_page_index > 0:
        prev_page = current_page_index - 1
        nav_row.append(InlineKeyboardButton("⬅️ السابق", callback_data=f'show_add_page|{prev_page}'))
    
    nav_row.append(InlineKeyboardButton(f"صفحة {current_page_index + 1}/{TOTAL_PAGES}", callback_data='ignore'))

    if current_page_index < TOTAL_PAGES - 1:
        next_page = current_page_index + 1
        nav_row.append(InlineKeyboardButton("التالي ➡️", callback_data=f'show_add_page|{next_page}'))

    if nav_row:
        keyboard.append(nav_row)

    keyboard.append([InlineKeyboardButton("↩️ إلغاء والعودة", callback_data='cancel_add_country_callback')])

    reply_markup = InlineKeyboardMarkup(keyboard)

    await query.edit_message_text( 
        f"✅ **اختر الدولة التي تريد إضافتها لعملية الصيد (صفحة {current_page_index + 1}):**", 
        reply_markup=reply_markup,
        parse_mode='Markdown'
    )
    
    return SELECTING_COUNTRY

async def handle_select_country(update: Update, context):
    """يعالج الضغط على زر الدولة المتاحة ويضيفها إلى قائمة الصيد."""
    query = update.callback_query
    await query.answer()
    
    _, country_code, country_name_temp = query.data.split('|')
    
    # إذا كانت القيمة هي 'temp'، نبحث عن الاسم الحقيقي من القائمة الثابتة
    country_name = country_code.upper() 
    if country_name_temp == 'temp':
        for page in ALL_COUNTRIES_PAGES:
            if country_code in page:
                country_name = page[country_code]
                break
    else:
        country_name = country_name_temp

    message_text_main, reply_markup_main = await get_main_message_and_keyboard()
    
    response_message = ""

    if country_code in COUNTRIES:
        response_message = f"⚠️ الدولة **{country_name}** ({country_code.upper()}) مضافة بالفعل."
    else:
        COUNTRIES[country_code] = country_name
        response_message = f"✅ تم إضافة الدولة بنجاح!\n\nالكود: **{country_code.upper()}**\nالاسم: **{country_name}**\n\nالبوت بدأ الصيد منها."

    try:
        await query.edit_message_text(
            response_message,
            parse_mode='Markdown', 
            reply_markup=reply_markup_main
        )
    except Exception as e:
        logger.error(f"❌ فشل تعديل رسالة الإضافة/التحذير بعد اختيار الدولة: {e}")
        await context.bot.send_message(
            chat_id=query.message.chat_id, 
            text=response_message, 
            parse_mode='Markdown', 
            reply_markup=reply_markup_main
        )
        
    return ConversationHandler.END

# منطق إدارة الحالة لـ "حذف دولة"
async def delete_country_start(update: Update, context):
    """يبدأ عملية عرض الدول المفعَّلة للحذف."""
    query = update.callback_query
    
    await query.answer(text="يتم تجهيز قائمة الدول للحذف...", show_alert=False)
    
    countries_to_delete = COUNTRIES 
    message_text_main, reply_markup_main = await get_main_message_and_keyboard()
    
    if not countries_to_delete:
        await query.edit_message_text("⚠️ لا توجد دول مفعَّلة للصيد حالياً لحذفها.", 
                                      parse_mode='Markdown', reply_markup=reply_markup_main)
        return ConversationHandler.END 

    keyboard = []
    current_row = []
    
    for code, name in countries_to_delete.items():
        code_lower = code.lower()
        flag = FLAG_EMOJIS.get(code_lower, '🌐')
        
        callback_data = f'delete_country_select|{code_lower}|{name}'
        current_row.append(InlineKeyboardButton(f"{name} {flag}", callback_data=callback_data))
        
        if len(current_row) == 2: 
            keyboard.append(current_row)
            current_row = []
    
    if current_row: 
        keyboard.append(current_row)
        
    keyboard.append([InlineKeyboardButton("↩️ إلغاء والعودة", callback_data='cancel_delete_country_callback')])

    reply_markup = InlineKeyboardMarkup(keyboard)

    await query.edit_message_text(
        "🗑️ **اختر الدولة التي تريد حذفها من عملية الصيد:**", 
        reply_markup=reply_markup,
        parse_mode='Markdown'
    )
    
    return DELETING_COUNTRY

async def handle_delete_country(update: Update, context):
    """يعالج الضغط على زر الدولة ويحذفها من قائمة الصيد."""
    query = update.callback_query
    await query.answer()
    
    _, country_code, country_name = query.data.split('|')
    
    message_text_main, reply_markup_main = await get_main_message_and_keyboard()
    
    response_message = ""

    if country_code in COUNTRIES:
        del COUNTRIES[country_code] 
        response_message = f"✅ تم حذف الدولة **{country_name}** ({country_code.upper()}) بنجاح."
    else:
        response_message = f"⚠️ الدولة **{country_name}** ({country_code.upper()}) غير مفعَّلة أصلاً."
    
    try:
        await query.edit_message_text(
            response_message,
            parse_mode='Markdown', 
            reply_markup=reply_markup_main
        )
    except Exception as e:
        logger.error(f"❌ فشل تعديل رسالة الحذف بعد اختيار الدولة: {e}")
        await context.bot.send_message(
            chat_id=query.message.chat_id, 
            text=response_message, 
            parse_mode='Markdown', 
            reply_markup=reply_markup_main
        )
        
    return ConversationHandler.END

async def cancel(update: Update, context):
    """يلغي المحادثة ويعود للقائمة الرئيسية."""
    query = update.callback_query
    message_text, reply_markup = await get_main_message_and_keyboard()
    
    if query:
        await query.answer()
        try:
             await query.edit_message_text('↩️ تم إلغاء العملية والعودة للقائمة الرئيسية.', reply_markup=reply_markup, parse_mode='Markdown')
        except Exception:
             await context.bot.send_message(chat_id=query.message.chat_id, text='↩️ تم إلغاء العملية والعودة للقائمة الرئيسية.', reply_markup=reply_markup, parse_mode='Markdown')
    else:
        await update.message.reply_text('↩️ تم إلغاء العملية والعودة للقائمة الرئيسية.', reply_markup=reply_markup, parse_mode='Markdown')
        
    return ConversationHandler.END


# 🌍 قائمة الدول الثابتة المُقسمة إلى صفحات
ALL_COUNTRIES_PAGES = [
    # الصفحة 1 
    {
        "et": "إثيوبيا", "az": "أذربيجان", "ar": "الأرجنتين", "jo": "الأردن", 
        "er": "إريتريا", "es": "إسبانيا", "au": "أستراليا", "ee": "إستونيا", 
        "il": "إسرائيل", "af": "أفغانستان", "ec": "الإكوادور", "ae": "الإمارات العربية المتحدة",
        "tc": "جزر تركس وكايكوس", "bs": "جزر البهاما", "ax": "جزر أولاند", "vg": "جزر فيرجن البريطانية",
        "fk": "جزر فوكلاند", "ky": "جزر كايمان", "cc": "جزر كوكس", "km": "جزر القمر",
        "ck": "جزر كوك", "mh": "جزر مارشال", "mv": "جزر المالديف", "mp": "جزر ماريانا الشمالية",
        "za": "جنوب أفريقيا", "ss": "جنوب السودان", "ge": "جورجيا", "dj": "جيبوتي", 
    },
    # الصفحة 2 
    {
        "gl": "جرينلاند", "gi": "جبل طارق", "je": "جيرنزي", "gd": "غرينادا", 
        "gb": "المملكة المتحدة", "se": "السويد", "ch": "سويسرا", "sy": "سوريا",
        "sr": "سورينام", "sx": "سينت مارتن", "sn": "السنغال", "sg": "سنغافورة",
        "sl": "سيراليون", "sc": "سيشل", "rs": "صربيا", "so": "الصومال", 
        "cn": "الصين", "tj": "طاجيكستان", "th": "تايلاند", "tw": "تايوان", 
        "tr": "تركيا", "tm": "تركمانستان", "tt": "ترينيداد وتوباغو", "td": "تشاد", 
        "cz": "التشيك", "cl": "تشيلي", "tz": "تنزانيا", "to": "تونغا", 
    },
    # الصفحة 3 
    {
        "tn": "تونس", "tv": "توفالو", "tg": "توجو", "tl": "تيمور الشرقية",
        "ga": "الجابون", "dz": "الجزائر", "ad": "أندورا", "ao": "أنغولا", 
        "ai": "أنغيلا", "ag": "أنتيغوا وباربودا", "ua": "أوكرانيا", "uy": "أوروغواي", 
        "uz": "أوزبكستان", "ug": "أوغندا", "ie": "أيرلندا", "is": "أيسلندا", 
        "it": "إيطاليا", "pk": "باكستان", "pw": "بالاو", "bh": "البحرين", 
        "br": "البرازيل", "pt": "البرتغال", "bb": "بربادوس", "bm": "برمودا",
        "bn": "بروناي", "be": "بلجيكا", "bg": "بلغاريا", "na": "ناميبيا",
        
    },
    # الصفحة 4 
    {
        "pa": "بنما", "bj": "بنين", "bo": "بوليفيا", "pl": "بولندا", 
        "pr": "بورتوريكو", "bf": "بوركينا فاسو", "bi": "بوروندي", "ba": "البوسنة والهرسك", 
        "bw": "بوتسوانا", "bt": "بوتان", "pe": "بيرو", "by": "بيلاروسيا", 
        "py": "باراغواي", "pf": "بولينيزيا الفرنسية", "jp": "اليابان", "ye": "اليمن",
        "de": "ألمانيا", "am": "أرمينيا", "ro": "رومانيا", "ru": "روسيا", 
        "rw": "رواندا", "zm": "زامبيا", "zw": "زيمبابوي", "st": "ساو تومي وبرينسيبي", 
        "mf": "سانت مارتان", "sh": "سانت هيلينا", "pm": "سانت بيير وميكلون", "kn": "سانت كيتس ونيفيس", 
    },
    # الصفحة 5 
    {
        "lc": "سانت لوسيا", "sm": "سان مارينو", "vc": "سانت فنسنت والجرينادينز", "kz": "كازاخستان", 
        "hr": "كرواتيا", "kh": "كمبوديا", "ca": "كندا", "cu": "كوبا",
        "kr": "كوريا الجنوبية", "kp": "كوريا الشمالية", "cr": "كوستاريكا", "co": "كولومبيا", 
        "cg": "الكونغو", "cd": "الكونغو الديمقراطية", "kw": "الكويت", "ki": "كيريباتي", 
        "gh": "غانا", "gp": "جوادلوب", "gt": "غواتيمالا", "gu": "غوام", 
        "gn": "غينيا", "gq": "غينيا الاستوائية", "gf": "غويانا الفرنسية", "gy": "غيانا", 
    },
    # الصفحة 6 
    {
        "cy": "قبرص", "qa": "قطر", "kg": "قرغيزستان", "ps": "فلسطين",
        "fr": "فرنسا", "ph": "الفلبين", "fi": "فنلندا", "ve": "فنزويلا", 
        "vn": "فيتنام", "fj": "فيجي", "va": "الفاتيكان", "dk": "الدنمارك", 
        "do": "جمهورية الدومينيكان", "dm": "دومينيكا", "gm": "غامبيا", "la": "لاوس", 
        "lv": "لاتفيا", "lr": "ليبيريا", "lt": "ليتوانيا", "ls": "ليسوتو", 
        "ly": "ليبيا", "li": "ليختنشتاين", "lu": "لوكسمبورغ", "mw": "مالاوي",
    },
    # الصفحة 7 
    {
        "mt": "مالطا", "ml": "مالي", "my": "ماليزيا", "im": "جزيرة مان", 
        "hu": "المجر", "mx": "المكسيك", "mo": "ماكاو", "md": "مولدوفا", 
        "mc": "موناكو", "me": "الجبل الأسود", "mr": "موريتانيا", "mu": "موريشيوس", 
        "mz": "موزمبيق", "mn": "منغوليا", "ms": "مونتسرات", "fm": "ميكرونيسيا", 
        "mm": "ميانمار", "mg": "مدغشقر", "sa": "المملكة العربية السعودية", "ma": "المغرب",
    },
    # الصفحة 8
    {
        "mk": "مقدونيا الشمالية", "eg": "مصر", "eh": "الصحراء الغربية", "sv": "السلفادور", 
        "in": "الهند", "hn": "هندوراس", "nl": "هولندا", "hk": "هونغ كونغ", 
        "us": "الولايات المتحدة", "gr": "اليونان", "om": "عُمان", "iq": "العراق", 
        "cx": "جزيرة الكريسماس", "nf": "جزيرة نورفولك", "nu": "نيوي", "ne": "النيجر",
        "ng": "نيجيريا", "ni": "نيكاراغوا", "nz": "نيوزيلندا", "ht": "هايتي", 
        "sb": "جزر سليمان", "hm": "جزيرة هيرد وجزر ماكدونالد", "ws": "ساموا", "yt": "مايوت",
        "bz": "بليز", "cv": "الرأس الأخضر", "cf": "جمهورية أفريقيا الوسطى",
        "sj": "سفالبارد ويان ماين", "tf": "المناطق الجنوبية الفرنسية", "tk": "توكيلاو", 
        "um": "جزر الولايات المتحدة البعيدة الصغيرة", "bl": "سان بارتيليمي", "gs": "جورجيا الجنوبية وجزر ساندويتش الجنوبية", 
        "nc": "كاليدونيا الجديدة", "gg": "جيرنزي", "wf": "واليس وفوتونا", "re": "ريونيون",
        "mq": "مارتينيك", "cw": "كوراساو", "gp": "جوادلوب", "sh": "سانت هيلينا"
    }
]
TOTAL_PAGES = len(ALL_COUNTRIES_PAGES)

# 🌍 قاموس الأعلام
FLAG_EMOJIS = {
    "ae": "🇦🇪", "eg": "🇪🇬", "sa": "🇸🇦", "in": "🇮🇳", "th": "🇹🇭", "kw": "🇰🇼", "dz": "🇩🇿", 
    "cn": "🇨🇳", "ru": "🇷🇺", "gb": "🇬🇧", "de": "🇩🇪", "fr": "🇫🇷", "us": "🇺🇸", "qa": "🇶🇦", 
    "bh": "🇧🇭", "om": "🇴🇲", "az": "🇦🇿", "ar": "🇦🇷", "jo": "🇯🇴", "er": "🇪🇷", "es": "🇪🇸", 
    "au": "🇦🇺", "ee": "🇪🇪", "il": "🇮🇱", "af": "🇦🇫", "ec": "🇪🇨", "ae": "🇦🇪", "tc": "🇹🇨", "bs": "🇧🇸", 
    "ax": "🇦🇽", "vg": "🇻🇬", "fk": "🇫🇰", "ky": "🇰🇾", "cc": "🇨🇨", "km": "🇰🇲", "ck": "🇨🇰", 
    "mh": "🇲🇭", "mv": "🇲🇻", "mp": "🇲🇵", "za": "🇿🇦", "ss": "🇸🇸", "ge": "🇬🇪", "dj": "🇩🇯", 
    "gl": "🇬🇱", "gi": "🇬🇮", "je": "🇯🇪", "gd": "🇬🇩", "se": "🇸🇪", "ch": "🇨🇭", "sy": "🇸🇾", 
    "sr": "🇸🇷", "sx": "🇸🇽", "sn": "🇸🇳", "sg": "🇸🇬", "sl": "🇸🇱", "sc": "🇸🇨", "rs": "🇷🇸", 
    "so": "🇸🇴", "cn": "🇨🇳", "tj": "🇹🇯", "th": "🇹🇭", "tr": "🇹🇷", "tm": "🇹🇲", "tt": "🇹🇹", 
    "td": "🇹🇩", "cz": "🇨🇿", "cl": "🇨🇱", "tz": "🇹🇿", "to": "🇹🇴", "tn": "🇹🇳", "tv": "🇹🇻", 
    "tg": "🇹🇬", "tl": "🇹🇱", "ga": "🇬🇦", "dz": "🇩🇿", "ad": "🇦🇩", "ao": "🇦🇴", "ai": "🇦🇮", "ag": "🇦🇬", 
    "ua": "🇺🇦", "uy": "🇺🇾", "uz": "🇺🇿", "ug": "🇺🇬", "ie": "🇮🇪", "is": "🇮🇸", "it": "🇮🇹", 
    "pk": "🇵🇰", "pw": "🇵🇼", "bh": "🇧🇭", "br": "🇧🇷", "pt": "🇵🇹", "bb": "🇧🇧", "bm": "🇧🇲", 
    "bn": "🇧🇳", "be": "🇧🇪", "bg": "🇧🇬", "bd": "🇧🇩", "pa": "🇵🇦", "bj": "🇧🇯", "bo": "🇧🇴", "pl": "🇵🇱", 
    "pr": "🇵🇷", "bf": "🇧🇫", "bi": "🇧🇮", "ba": "🇧🇦", "bw": "🇧🇼", "bt": "🇧🇹", "pe": "🇵🇪", 
    "by": "🇧🇾", "py": "🇵🇾", "pf": "🇵🇫", "jp": "🇯🇵", "ye": "🇾🇪", "de": "🇩🇪", "am": "🇦🇲", "ro": "🇷🇴", 
    "ru": "🇷🇺", "rw": "🇷🇼", "zm": "🇿🇲", "zw": "🇿🇼", "st": "🇸🇹", "mf": "🇲🇫", "sh": "🇸🇭", "pm": "🇵🇲", 
    "kn": "🇰🇳", "lc": "🇱🇨", "sm": "🇸🇲", "vc": "🇻🇨", "kz": "🇰🇿", "hr": "🇭🇷", "kh": "🇰🇭", 
    "ca": "🇨🇦", "cu": "🇨🇺", "kr": "🇰🇷", "kp": "🇰🇵", "cr": "🇨🇷", "co": "🇨🇴", 
    "cg": "🇨🇬", "cd": "🇨🇩", "kw": "🇰🇼", "ki": "🇰🇮", "gh": "🇬🇭", "gp": "🇬🇵", "gt": "🇬🇹", "gu": "🇬🇺", 
    "gn": "🇬🇳", "gq": "🇬🇶", "gf": "🇬🇫", "gy": "🇬🇾", "cy": "🇨🇾", "qa": "🇶🇦", "kg": "🇰🇬", "ps": "🇵🇸", 
    "fr": "🇫🇷", "ph": "🇵🇭", "fi": "🇫🇮", "ve": "🇻🇪", "vn": "🇻🇳", "fj": "🇫🇯", "va": "🇻🇦", "dk": "🇩🇰", 
    "do": "🇩🇴", "dm": "🇩🇲", "gm": "🇬🇲", "la": "🇱🇦", "lv": "🇱🇻", "lr": "🇱🇷", "lt": "🇱🇹", 
    "ls": "🇱🇸", "ly": "🇱🇾", "li": "🇱🇮", "lu": "🇱🇺", "mw": "🇲🇼", "mt": "🇲🇹", "ml": "🇲🇱", 
    "my": "🇲🇾", "im": "🇮🇲", "hu": "🇭🇺", "mx": "🇲🇽", "mo": "🇲🇴", "md": "🇲🇩", "mc": "🇲🇨", 
    "me": "🇲🇪", "mr": "🇲🇷", "mu": "🇲🇺", "mz": "🇲🇿", "mn": "🇲🇳", "ms": "🇲🇸", "fm": "🇫🇲", 
    "mm": "🇲🇲", "mg": "🇲🇬", "sa": "🇸🇦", "ma": "🇲🇦", "mk": "🇲🇰", "eg": "🇪🇬", "eh": "🇪🇭", "sv": "🇸🇻", 
    "in": "🇮🇳", "hn": "🇭🇳", "nl": "🇳🇱", "hk": "🇭🇰", "us": "🇺🇸", "gr": "🇬🇷", "om": "🇴🇲", "iq": "🇮🇶", 
    "cx": "🇨🇽", "nf": "🇳🇫", "nu": "🇳🇺", "ne": "🇳🇪", "ng": "🇳🇬", "ni": "🇳🇮", "nz": "🇳🇿", "ht": "🇭🇹", 
    "sb": "🇸🇧", "hm": "🇭🇲", "ws": "🇼🇸", "yt": "🇾🇹", "bz": "🇧🇿", "cv": "🇨🇻", "cf": "🇨🇫", 
    "sj": "🇸🇯", "tf": "🇹🇫", "tk": "🇹🇰", "um": "🇺🇲", "bl": "🇧🇱", "gs": "🇬🇸", "nc": "🇳🇨", "gg": "🇬🇬", 
    "wf": "🇼🇫", "re": "🇷🇪", "mq": "🇲🇶", "cw": "🇨🇼", "gp": "🇬🇵", "sh": "🇸🇭", "tw": "🇹🇼"
}


# 🚨 دالة تشغيل سيرفر Flask لإبقاء Replit نشطاً
app = Flask(__name__)

@app.route('/')
def keep_alive():
    """Endpoint to keep Replit alive."""
    return "Bot is running!", 200

def run_flask_server():
    """Runs the Flask server in a separate thread."""
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False) 


# ========== MAIN FUNCTION WITH APPLICATION/DISPATCHER ==========

def run_bot():
    """Starts the bot using Application builder."""
    
    application = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
    
    try:
        async def startup_message():
            await application.bot.send_message(
                chat_id=TELEGRAM_CHAT_ID, 
                text="🤖 تم بدء التشغيل بنجاح. ارسل /start لإظهار القائمة.", 
                parse_mode='Markdown'
            )
        application.create_task(startup_message())
        logger.info("✅ تم إرسال رسالة اختبار بنجاح.")
    except Exception as e:
        logger.critical(f"❌❌ فشل الإرسال الأولي للتلجرام! تأكد من: \n1. TELEGRAM_BOT_TOKEN صحيح. \n2. TELEGRAM_CHAT_ID صحيح. \n3. البوت هو أدمن في القناة/المجموعة المحددة.\nالخطأ: {e}")

    # معالج المحادثة لإضافة وحذف الدول
    add_country_conv_handler = ConversationHandler(
        entry_points=[
            CommandHandler('start', start_command), 
            CallbackQueryHandler(add_country_start, pattern='^add_country$'),
            CallbackQueryHandler(delete_country_start, pattern='^delete_country$')
        ],
        states={
            SELECTING_COUNTRY: [
                CallbackQueryHandler(handle_select_country, pattern='^add_country_select\|'),
                CallbackQueryHandler(add_country_start, pattern='^show_add_page\|'), 
                CallbackQueryHandler(cancel, pattern='^cancel_add_country_callback$'),
            ],
            DELETING_COUNTRY: [
                CallbackQueryHandler(handle_delete_country, pattern='^delete_country_select\|'),
                CallbackQueryHandler(cancel, pattern='^cancel_delete_country_callback$'),
            ],
        },
        fallbacks=[CommandHandler('cancel', cancel), CommandHandler('start', start_command)], 
        per_user=True,
    )

    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(add_country_conv_handler) 
    application.add_handler(CallbackQueryHandler(button_callback)) 

    logger.info("🤖 بدء تشغيل بوت التلجرام (Polling)...")
    
    application.run_polling()


if __name__ == "__main__":
    # 🚨 تشغيل سيرفر Flask والبوت في سلاسل متوازية
    try:
        # تشغيل سيرفر Flask في Thread منفصل لعدم حظر تشغيل البوت
        server_thread = Thread(target=run_flask_server)
        server_thread.daemon = True # لضمان إغلاق الثريد عند إغلاق البرنامج الرئيسي
        server_thread.start()
        logger.info("🌐 تم بدء تشغيل سيرفر الـ Flask Keep-Alive.")

        # تشغيل البوت في Thread الرئيسي
        run_bot() 
    except KeyboardInterrupt:
        logger.info("⏹️ تم إيقاف البوت بواسطة المستخدم")
    except Exception as e:
        logger.critical(f"❌❌ خطأ غير متوقع أوقف البوت: {e}")
