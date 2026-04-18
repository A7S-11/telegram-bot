import telebot
import requests
import threading
import logging
import time
from queue import Queue
import config

# إعداد السجلات لمراقبة البوت
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

spam_lock = threading.Lock()
user_last_request = {}
task_queue = Queue()

def start_bot():
    bot = telebot.TeleBot(config.TOKEN)

    def rushing_worker(worker_id):
        logging.info(f"Worker-{worker_id} Online.")
        while True:
            task = task_queue.get()
            try:
                user_id = task['user_id']
                link = task['link']
                retry_count = task.get('retry', 0)

                success = execute_task(bot, user_id, link)

                # إذا فشل، نستخدم Timer لإعادة المحاولة بدون حجز العامل
                if not success and retry_count < 3:
                    task['retry'] = retry_count + 1
                    threading.Timer(15.0, lambda: task_queue.put(task)).start()
                    logging.warning(f"Worker-{worker_id}: Re-queueing for {user_id}")
                    
            except Exception as e:
                logging.error(f"Worker Error: {e}")
            finally:
                task_queue.task_done()

    def execute_task(bot_instance, user_id, link):
        try:
            payload = {
                'key': config.SMM_KEY,
                'action': 'add',
                'service': config.SERVICE_ID,
                'link': link,
                'quantity': '1000'
            }
            # طلب API مع حماية بـ Timeout
            response = requests.post(config.SMM_URL, data=payload, timeout=12)
            
            if response.status_code == 200:
                try:
                    result = response.json()
                    # فحص النجاح بناءً على محتوى الـ JSON
                    if 'order' in result or result.get('status') == 'success':
                        safe_send(bot_instance, user_id, f"✅ تم البدء بنجاح!\n🔗 الرابط: {link}\n🆔 رقم الطلب: {result.get('order', 'N/A')}")
                        return True
                    else:
                        logging.error(f"API Rejected: {result.get('error')}")
                except:
                    logging.error("Invalid JSON response.")
            return False
        except Exception as e:
            logging.error(f"Network Error: {e}")
            return False

    def safe_send(bot_instance, user_id, text):
        try:
            bot_instance.send_message(user_id, text)
        except:
            pass

    @bot.message_handler(func=lambda m: m.text and "tiktok.com" in m.text)
    def handle_link(message):
        user_id = message.from_user.id
        current_time = time.time()

        # حماية من الـ Spam باستخدام الـ Lock
        with spam_lock:
            last_time = user_last_request.get(user_id, 0)
            if current_time - last_time < 15:
                safe_send(bot, user_id, "⚠️ هدأ اللعب! انتظر 15 ثانية بين الروابط.")
                return
            user_last_request[user_id] = current_time

        task_queue.put({'user_id': message.chat.id, 'link': message.text, 'retry': 0})
        safe_send(bot, message.chat.id, "📥 تم! طلبك في الطابور وسيبدأ الرشق الآن.")

    # تشغيل 3 عمال لمعالجة الطلبات بالتوازي
    for i in range(3):
        threading.Thread(target=rushing_worker, args=(i+1,), daemon=True).start()

    bot.polling(none_stop=True)

# نظام إعادة التشغيل التلقائي
if __name__ == "__main__":
    while True:
        try:
            logging.info("Starting Bot System...")
            start_bot()
        except Exception as e:
            logging.error(f"Crashed: {e}. Restarting in 5s...")
            time.sleep(5)