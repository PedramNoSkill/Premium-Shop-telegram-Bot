import csv
import io
import itertools
import json
import logging
import os
import random
import re
import time
import base64
import asyncio
import uuid
from datetime import datetime ,timedelta ,time as dt_time
from zoneinfo import ZoneInfo

try :
    from dotenv import load_dotenv
    load_dotenv ()
except ImportError :
    logging .warning ("python-dotenv یافت نشد. نصب کن: pip install python-dotenv")

try :
    import httpx
    HAS_HTTPX =True
except ImportError :
    HAS_HTTPX =False
    logging .warning ("httpx یافت نشد. نصب کن: pip install httpx")

try :
    from tonutils .contracts import WalletV5R1
    from tonutils .clients .http .toncenter import ToncenterClient
    from ton_core import NetworkGlobalID
    from pytoniq_core import Cell ,Address
    HAS_TONUTILS =True
except ImportError :
    HAS_TONUTILS =False
    logging .warning ("tonutils یافت نشد. برای امضای خودکار (ولت W5) نصب کن: pip install tonutils")

try :
    import jdatetime
    HAS_JDATETIME =True
except ImportError :
    HAS_JDATETIME =False

from telegram import (
InlineKeyboardButton ,
InlineKeyboardMarkup ,
InlineQueryResultCachedPhoto ,
KeyboardButton ,
LabeledPrice ,
ReplyKeyboardMarkup ,
Update ,
)
from telegram .error import TelegramError
from telegram .ext import (
Application ,
CallbackQueryHandler ,
CommandHandler ,
ContextTypes ,
InlineQueryHandler ,
MessageHandler ,
PreCheckoutQueryHandler ,
filters ,
)

logging .basicConfig (
format ="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
level =logging .INFO ,
)



def _env (name ,default ="Paste Here"):
    return os .getenv (name ,default )

def _int_env (name ,default =0 ):
    try :
        return int (_env (name ,str (default )))
    except (TypeError ,ValueError ):
        return default

def _int_list_env (name ):
    return [int (item .strip ())for item in _env (name ,"Paste Here").split (",")if item .strip ().isdigit ()]
BOT_TOKEN =_env ("BOT_TOKEN")
ADMIN_CHAT_IDS =_int_list_env ("ADMIN_CHAT_IDS")
ORDERS_GROUP_ID =_int_env ("ORDERS_GROUP_ID")
REQUIRED_CHANNEL =_env ("REQUIRED_CHANNEL")
REPORTS_CHANNEL =_env ("REPORTS_CHANNEL")

FORCE_JOIN_CHANNELS =[c for c in (REPORTS_CHANNEL ,REQUIRED_CHANNEL )if c !="Paste Here"]
BOT_USERNAME =_env ("BOT_USERNAME")

try :
    DATA_FILE =os .path .join (os .path .dirname (os .path .abspath (__file__ )),"giftix_data.json")
except NameError :
    DATA_FILE =os .path .join (os .path .expanduser ("~"),"giftix_data.json")
CARD_NUMBER =_env ("CARD_NUMBER")
CARD_HOLDER =_env ("CARD_HOLDER")

TON_PRICE =298225
MIN_TON =0.1


MARKETAPP_API_URL ="https://api.marketapp.org/v1/fragment/stars/buy/"
MARKETAPP_PREMIUM_API_URL ="https://api.marketapp.org/v1/fragment/premium/buy/"
MARKETAPP_GIVEAWAY_API_URL ="https://api.marketapp.org/v1/fragment/stars-giveaway/buy/"
MARKETAPP_TOPUP_API_URL ="https://api.marketapp.org/v1/fragment/telegram-topup/pay/"


PREMIUM_INLINE_PHOTO_ID =_env ("PREMIUM_INLINE_PHOTO_ID")
MARKETAPP_API_TOKEN =_env ("MARKETAPP_API_TOKEN")
MARKETAPP_CURRENCY ="GRAM"






TONCENTER_API_KEY =_env ("TONCENTER_API_KEY")




WALLET_MNEMONIC =os .environ .get ("WALLET_MNEMONIC","").split ()


CHARG_ASK_EMOJI_ID =_env ("CHARG_ASK_EMOJI_ID")



LOW_STARS_THRESHOLD =155
LOW_TON_THRESHOLD =5.0


ADMIN_TON_WALLET_ADDRESS =_env ("ADMIN_TON_WALLET_ADDRESS")
TON_BALANCE_API_URL =_env ("TON_BALANCE_API_URL")

async def get_admin_star_balance (context :ContextTypes .DEFAULT_TYPE )->int :

    try :
        star_amount =await context .bot .get_my_star_balance ()
        return star_amount .amount
    except Exception :
        logging .exception ("خطا در گرفتن موجودی واقعی استارز از تلگرام")
        return 0

async def get_ton_incoming_transactions (limit :int =30 )->list [dict ]:



    if not HAS_HTTPX :
        return []
    url ="https://toncenter.com/api/v2/getTransactions"
    params ={"address":ADMIN_TON_WALLET_ADDRESS ,"limit":limit ,"api_key":TONCENTER_API_KEY }
    try :
        async with httpx .AsyncClient (timeout =15 )as client :
            r =await client .get (url ,params =params )
            if r .status_code !=200 :
                logging .warning (f"خطای toncenter getTransactions: status {r .status_code }")
                return []
            data =r .json ()
            if not data .get ("ok"):
                return []
            out =[]
            for tx in data .get ("result",[]):
                in_msg =tx .get ("in_msg")or {}
                value =in_msg .get ("value")
                if value is None :
                    continue
                comment =(in_msg .get ("message")or "").strip ()
                tx_hash =tx .get ("transaction_id",{}).get ("hash","")
                utime =tx .get ("utime",0 )
                out .append ({
                "hash":tx_hash ,
                "amount_ton":int (value )/1_000_000_000 ,
                "comment":comment ,
                "utime":utime ,
                })
            return out
    except Exception :
        logging .exception ("خطا در گرفتن تراکنش‌های ولت TON از toncenter")
        return []

async def get_ton_outgoing_transactions (limit :int =30 )->list [dict ]:



    if not HAS_HTTPX :
        return []
    url ="https://toncenter.com/api/v2/getTransactions"
    params ={"address":ADMIN_TON_WALLET_ADDRESS ,"limit":limit ,"api_key":TONCENTER_API_KEY }
    try :
        async with httpx .AsyncClient (timeout =15 )as client :
            r =await client .get (url ,params =params )
            if r .status_code !=200 :
                logging .warning (f"خطای toncenter getTransactions (خروجی): status {r .status_code }")
                return []
            data =r .json ()
            if not data .get ("ok"):
                return []
            out =[]
            for tx in data .get ("result",[]):
                tx_hash =tx .get ("transaction_id",{}).get ("hash","")
                utime =tx .get ("utime",0 )
                for om in (tx .get ("out_msgs")or []):
                    value =om .get ("value")
                    if value is None :
                        continue
                    out .append ({
                    "hash":tx_hash ,
                    "destination":om .get ("destination",""),
                    "amount_nano":int (value ),
                    "utime":utime ,
                    })
            return out
    except Exception :
        logging .exception ("خطا در گرفتن تراکنش‌های خروجی ولت TON از toncenter")
        return []


def normalize_ton_address (addr :str )->str :


    try :
        return Address (addr ).to_str (is_user_friendly =False ).lower ()
    except Exception :
        return (addr or "").strip ().lower ()


async def find_outgoing_tx_hash (destination :str ,amount_nano :int ,since_ts :float ,tries :int =5 ,delay :float =4.0 )->str :



    if not HAS_TONUTILS :
        return "-"
    dest_norm =normalize_ton_address (destination )
    for _ in range (tries ):
        await asyncio .sleep (delay )
        txs =await get_ton_outgoing_transactions ()
        for tx in txs :
            if not tx ["hash"]:
                continue
            if normalize_ton_address (tx ["destination"])!=dest_norm :
                continue
            if tx ["utime"]and tx ["utime"]<since_ts -30 :
                continue
            if abs (tx ["amount_nano"]-amount_nano )>3_000_000 :
                continue
            return tx ["hash"]
    return "-"


async def find_matching_ton_deposit (memo :str ,min_amount_ton :float ,since_ts :float )->dict |None :






    TON_CHECK_TOLERANCE =0.0005
    txs =await get_ton_incoming_transactions ()
    for tx in txs :
        if tx ["comment"]!=memo :
            continue
        if tx ["hash"]in USED_TON_TX_HASHES :
            continue
        if tx ["utime"]and tx ["utime"]<since_ts -60 :
            continue
        if tx ["amount_ton"]+TON_CHECK_TOLERANCE <min_amount_ton :
            continue
        return tx
    return None

async def get_admin_ton_balance ()->float :


    if not HAS_HTTPX :
        return 0.0
    try :
        async with httpx .AsyncClient (timeout =10 )as client :
            r =await client .get (TON_BALANCE_API_URL ,params ={"address":ADMIN_TON_WALLET_ADDRESS })
            if r .status_code !=200 :
                logging .warning (f"خطای Wallet API: status {r .status_code }")
                return 0.0
            data =r .json ()
            balance_nano =data .get ("result")
            if balance_nano is None :
                balance_nano =data .get ("balance",0 )
            return int (balance_nano )/1_000_000_000
    except Exception :
        logging .exception ("خطا در گرفتن موجودی ولت TON ادمین از Wallet API")
        return 0.0







_SELF_BOT_DIR =os .path .dirname (os .path .abspath (__file__ ))
HIDDEN_GIFT_QUEUE_DIR =os .path .join (_SELF_BOT_DIR ,"hidden_gift_queue")
HIDDEN_GIFT_RESULTS_DIR =os .path .join (_SELF_BOT_DIR ,"hidden_gift_results")
os .makedirs (HIDDEN_GIFT_QUEUE_DIR ,exist_ok =True )
os .makedirs (HIDDEN_GIFT_RESULTS_DIR ,exist_ok =True )


async def send_hidden_gift_via_selfbot (username :str ,gift_id :str ,comment :str |None ,timeout :float =20.0 ):




    req_id =uuid .uuid4 ().hex
    req_path =os .path .join (HIDDEN_GIFT_QUEUE_DIR ,f"{req_id }.json")
    result_path =os .path .join (HIDDEN_GIFT_RESULTS_DIR ,f"{req_id }.json")

    tmp_path =req_path +".tmp"
    with open (tmp_path ,"w",encoding ="utf-8")as f :
        json .dump ({"req_id":req_id ,"username":username ,"gift_id":gift_id ,"comment":comment },f ,ensure_ascii =False )
    os .replace (tmp_path ,req_path )

    deadline =time .time ()+timeout
    while time .time ()<deadline :
        if os .path .exists (result_path ):
            try :
                with open (result_path ,"r",encoding ="utf-8")as f :
                    result =json .load (f )
            except Exception :
                result ={"status":"error","error":"فایل نتیجه خراب بود"}
            finally :
                try :
                    os .remove (result_path )
                except Exception :
                    pass
            if result .get ("status")=="ok":
                return True ,None
            return False ,result .get ("error","نامشخص")
        await asyncio .sleep (0.5 )

    try :
        os .remove (req_path )
    except Exception :
        pass
    return False ,"یوزربات (Self.py) جواب نداد؛ احتمالاً روشن نیست."


async def auto_send_gift_order (context :ContextTypes .DEFAULT_TYPE ,order :dict ):









    gift_key =order .get ("key")
    gift_info =GIFTS .get (gift_key ,{})
    gift_stars =gift_info .get ("stars",0 )
    gift_id =gift_info .get ("gift_id")
    recipient_username =(order .get ("username")or "").strip ()
    recipient_id =USERNAME_TO_ID .get (recipient_username .lower ())if recipient_username else None
    comment =order .get ("comment")or None

    if not gift_id :
        return False ,f"\n{custom_emoji ('🚫',"Paste Here")} این گیفت واقعی نیست؛ دستی بفرست."

    if order .get ("hidden"):
        if not recipient_username :
            return False ,f"\n{custom_emoji ('⚠️',"Paste Here")} یوزرنیم گیرنده نامشخصه؛ دستی بفرست."
        ok ,err =await send_hidden_gift_via_selfbot (recipient_username ,gift_id ,comment )
        if ok :
            return True ,""
        return False ,f"\n{custom_emoji ('🙈',"Paste Here")} ارسال خودکار مخفی ناموفق بود ({err })؛ دستی بفرست."

    if not recipient_id :
        return False ,f"\n{custom_emoji ('⚠️',"Paste Here")} گیرنده ({recipient_username or '---'}) ربات رو استارت نکرده؛ دستی بفرست."
    if gift_stars and gift_stars >(real_star_balance :=await get_admin_star_balance (context )):
        return False ,f"\n{custom_emoji ('⚠️',"Paste Here")} موجودی استارز کافی نیست (باقی‌مانده: {fmt (real_star_balance )})؛ دستی بفرست."

    try :
        await context .bot .send_gift (user_id =recipient_id ,gift_id =gift_id ,text =comment )
        return True ,""
    except Exception :
        logging .exception ("خطا در ارسال خودکار گیفت")
        return False ,f"\n{custom_emoji ('⚠️',"Paste Here")} ارسال خودکار ناموفق بود؛ دستی بفرست."

PREMIUM_PRICES ={
"3":1750000 ,
"6":2841000 ,
"12":4950000 ,
}


try :
    TEHRAN_TZ =ZoneInfo ("Asia/Tehran")
except Exception :
    from datetime import timezone ,timedelta
    logging .warning (
    "دیتابیس tzdata پیدا نشد؛ از افست ثابت +03:30 استفاده می‌شه. "
    "برای دقت کامل (با احتساب تغییر ساعت رسمی احتمالی) نصب کن: pip install tzdata"
    )
    TEHRAN_TZ =timezone (timedelta (hours =3 ,minutes =30 ))

REFERRAL_COMMISSION_PERCENT =5
REFERRAL_SIGNUP_BONUS =1000
REFERRAL_POINTS_REQUIRED =7
REFERRAL_REWARD_GIFTS =["teddy","heart"]





AFFILIATE_COMMISSION_PERCENT =10

STARS_PRICE =2847
STARS_MIN =50

GIFT_STAR_PRICE =3514

BASE_TON_PRICE =298225
BASE_STARS_PRICE =2637
BASE_PREMIUM_PRICES ={"3":1577000 ,"6":2560000 ,"12":4460000 }

STARS_USDT_COST =0.015
PREMIUM_USDT_COST ={"3":12 ,"6":16 ,"12":29 }

PROFIT_PERCENT ={
"ton":10 ,
"stars":8 ,
"gift":21 ,
"premium":11 ,
"tonbal":10 ,
}
TON_PRICE_API_URL =_env ("TON_PRICE_API_URL")
TETHER_MARKUP_TOMAN =500
TETHER_PRICE =0

def custom_emoji (tag_emoji :str ,emoji_id :str )->str :
    if not emoji_id or emoji_id =="Paste Here":
        return tag_emoji
    return f'<tg-emoji emoji-id="{emoji_id }">{tag_emoji }</tg-emoji>'


_MENU_BUTTON_PREFIX_RE =re .compile (
r'^(?:[\s\u200c]|[\U0001F000-\U0001FAFF\u2190-\u21FF\u2300-\u27BF\u2B00-\u2BFF\uFE0F\u200D]|\|)+'
)

def normalize_menu_text (text :str )->str :



    if not text :
        return text
    return _MENU_BUTTON_PREFIX_RE .sub ("",text ).strip ()


def recalc_prices ()->None :
    global STARS_PRICE ,GIFT_STAR_PRICE ,TON_PRICE
    STARS_PRICE =round (BASE_STARS_PRICE *(1 +PROFIT_PERCENT ["stars"]/100 ))
    GIFT_STAR_PRICE =round (BASE_STARS_PRICE *(1 +PROFIT_PERCENT ["gift"]/100 ))
    TON_PRICE =round (BASE_TON_PRICE *(1 +PROFIT_PERCENT ["ton"]/100 ))
    for plan ,base in BASE_PREMIUM_PRICES .items ():
        PREMIUM_PRICES [plan ]=round (base *(1 +PROFIT_PERCENT ["premium"]/100 ))

    for key ,g in GIFTS .items ():
        g ["price"]=round (g ["stars"]*GIFT_STAR_PRICE )
GIFTS ={


"teddy":{"name":"تدی","emoji":"","stars":15 ,"icon":"Paste Here","gift_id":"Paste Here"},
"heart":{"name":"قلب","emoji":"","stars":15 ,"icon":"Paste Here","gift_id":"Paste Here"},
"rose":{"name":"گل رز","emoji":"","stars":25 ,"icon":"Paste Here","gift_id":"Paste Here"},
"kado":{"name":"کادو","emoji":"","stars":25 ,"icon":"Paste Here","gift_id":"Paste Here"},
"rocket":{"name":"سفینه","emoji":"","stars":50 ,"icon":"Paste Here","gift_id":"Paste Here"},
"trophy":{"name":"جام","emoji":"","stars":100 ,"icon":"Paste Here","gift_id":"Paste Here"},
"champagne":{"name":"شامپاین","emoji":"","stars":50 ,"icon":"Paste Here","gift_id":"Paste Here"},
"flowers":{"name":"گل","emoji":"","stars":50 ,"icon":"Paste Here","gift_id":"Paste Here"},
"cake":{"name":"کیک","emoji":"🎂","stars":50 ,"icon":None ,"gift_id":"Paste Here"},
"ring":{"name":"حلقه","emoji":"","stars":100 ,"icon":"Paste Here","gift_id":"Paste Here"},
"diamond":{"name":"الماس","emoji":"","stars":100 ,"icon":"Paste Here","gift_id":"Paste Here"},
"heart_val":{"name":"قلب ولن","emoji":"","stars":52 ,"icon":"Paste Here","gift_id":"Paste Here"},
"bear_val":{"name":"خرس ولن","emoji":"","stars":52 ,"icon":"Paste Here","gift_id":"Paste Here"},
"bear_wday":{"name":"خرس روز زن","emoji":"","stars":52 ,"icon":"Paste Here","gift_id":"Paste Here"},
"bear_april":{"name":"خرس پولدار","emoji":"","stars":52 ,"icon":"Paste Here","gift_id":"Paste Here"},
"bear_xmas":{"name":"خرس کریسمسی","emoji":"","stars":52 ,"icon":"Paste Here","gift_id":"Paste Here"},
"bear_patrick":{"name":"خرس کارگر","emoji":"","stars":52 ,"icon":"Paste Here","gift_id":"Paste Here"},
"teddy_bunny":{"name":"تدی خرگوش","emoji":"","stars":50 ,"icon":"Paste Here","gift_id":"Paste Here"},
"teddy_clown":{"name":"تدی دلقک","emoji":"","stars":50 ,"icon":"Paste Here","gift_id":"Paste Here"},
"teddy_wcup":{"name":"تدی جام جهانی","emoji":"","stars":50 ,"icon":"Paste Here","gift_id":"Paste Here"},
}

for _g in GIFTS .values ():
    _g ["price"]=round (_g ["stars"]*GIFT_STAR_PRICE )
recalc_prices ()



SELF_ONLY_GIFTS ={
"heart_val","bear_val","bear_wday","bear_april",
"bear_xmas","bear_patrick","teddy_bunny","teddy_clown",
}

USERS :dict ={}
USER_NAMES :dict ={}
USERNAME_TO_ID :dict ={}
TOPUP_REQUESTS :dict ={}
CARD_VERIFICATION_REQUESTS :dict ={}
CARD_VERIFICATION_THRESHOLD =1_000_000
ORDERS :dict ={}
ADMIN_WAITING_REJECT :dict ={}
SUPPORT_TICKETS :dict ={}
ADMIN_WAITING_SUPPORT_REPLY :dict ={}
PENDING_REFERRALS :dict ={}
PENDING_AFFILIATES :dict ={}
AFFILIATES :dict ={}
BOT_ENABLED =True
REFERRAL_POINTS_ENABLED =False
DISCOUNT_CODES :dict ={}
GIFT_CODES :dict ={}
TOPUP_LOG :list =[]
USED_TON_TX_HASHES :set =set ()
ORDER_LOG :list =[]
BLOCKED_USERS :set =set ()
_counter =itertools .count (1 )

def log_order (order_id :str ,order :dict )->None :

    entry =dict (order )
    entry ["order_id"]=order_id
    entry .setdefault ("ts",time .time ())
    ORDER_LOG .append (entry )

def mark_order_log_done (order_id :str )->None :




    for entry in ORDER_LOG :
        if entry .get ("order_id")==order_id :
            entry ["status"]="done"
            entry .setdefault ("done_ts",time .time ())
            break
    apply_affiliate_commission (order_id )

def order_profit_amount (order_type :str ,final_price :int )->int :

    percent =PROFIT_PERCENT .get (order_type ,0 )
    if not percent or final_price <=0 :
        return 0
    return round (final_price -(final_price /(1 +percent /100 )))

def is_user_blocked (uid :int )->bool :
    return uid in BLOCKED_USERS


def user_blocked_notice_text ()->str :
    return (
    f"{custom_emoji ('🚫',"Paste Here")} شما از استفاده از ربات مسدود شده‌اید.\n\n"
    "<b>متأسفانه دسترسی شما به این ربات محدود شده است و در حال حاضر امکان استفاده از خدمات آن را ندارید.</b>\n\n"
    f"{custom_emoji ('✅',"Paste Here")} اگر فکر می‌کنید این مورد به اشتباه رخ داده است، می‌توانید با "
    f'<a href="https://t.me/{SUPPORT_USERNAME }">پشتیبانی</a> ربات در ارتباط باشید'
    )


def user_unblocked_notice_text ()->str :
    return (
    f"{custom_emoji ('✅',"Paste Here")} شما از ربات آن‌بلاک شدید.\n\n"
    f"اکنون دوباره می‌توانید از تمامی امکانات و خدمات ربات بدون محدودیت استفاده کنید. "
    f"خوش آمدید! {custom_emoji ('✅',"Paste Here")}"
    )


def get_user (uid :int )->dict :
    if uid not in USERS :
        USERS [uid ]={
        "balance":0 ,
        "discount_balance":0 ,
        "score":0 ,
        "referrals":0 ,
        "referrer_id":None ,
        "orders":[],
        "active_discount_code":None ,
        "affiliate_of":None ,
        "joined_ts":time .time (),
        "card_verified":False ,
        "card_last4":None ,
        "card_holder_name":None ,
        }
    USERS [uid ].setdefault ("active_discount_code",None )
    USERS [uid ].setdefault ("affiliate_of",None )
    USERS [uid ].setdefault ("joined_ts",0 )
    USERS [uid ].setdefault ("card_verified",False )
    USERS [uid ].setdefault ("card_last4",None )
    USERS [uid ].setdefault ("card_holder_name",None )
    return USERS [uid ]

def get_affiliate_stats (uid :int )->dict :

    if uid not in AFFILIATES :
        AFFILIATES [uid ]={
        "invited":0 ,
        "purchases":0 ,
        "wallet":0 ,
        "total_commission":0 ,
        "history":[],
        }
    entry =AFFILIATES [uid ]
    entry .setdefault ("invited",0 )
    entry .setdefault ("purchases",0 )
    entry .setdefault ("wallet",0 )
    entry .setdefault ("total_commission",0 )
    entry .setdefault ("history",[])
    return entry

def is_discount_expired (entry :dict )->bool :
    return time .time ()>entry .get ("expires_at",0 )

def apply_first_purchase_discount (user_id :int ,price :int )->int :

    u =get_user (user_id )
    code =u .get ("active_discount_code")
    if not code :
        return price
    entry =DISCOUNT_CODES .get (code )
    if not entry or is_discount_expired (entry ):
        return price
    percent =entry .get ("percent",0 )
    return max (round (price *(1 -percent /100 )),0 )

def consume_discount_code_if_active (user_id :int )->None :

    u =get_user (user_id )
    u ["active_discount_code"]=None

async def try_redeem_discount_code (update :Update ,user ,raw_text :str )->bool :


    possible_code =raw_text .strip ().upper ()
    if not possible_code or " "in possible_code or possible_code not in DISCOUNT_CODES :
        return False
    entry =DISCOUNT_CODES [possible_code ]
    if is_discount_expired (entry )or entry .get ("used_count",0 )>=entry .get ("limit",0 ):
        await update .message .reply_text (discount_expired_text (),reply_markup =discount_code_back_kb (),parse_mode ="HTML",do_quote =True )
        return True
    entry ["used_count"]=entry .get ("used_count",0 )+1
    u =get_user (user .id )
    u ["active_discount_code"]=possible_code
    save_data ()
    await update .message .reply_text (discount_found_text (entry ["percent"]),parse_mode ="HTML",do_quote =True )
    return True

async def notify_admins_and_group (context :ContextTypes .DEFAULT_TYPE ,text :str ,reply_markup =None ,parse_mode =None ,order_id :str =None )->None :
    refs =[]
    for _admin_id in ADMIN_CHAT_IDS :
        try :
            msg =await context .bot .send_message (_admin_id ,text ,reply_markup =reply_markup ,parse_mode =parse_mode )
            refs .append ({"chat_id":_admin_id ,"message_id":msg .message_id })
        except Exception :
            logging .exception ("خطا در ارسال سفارش به ادمین")
    try :
        msg =await context .bot .send_message (ORDERS_GROUP_ID ,text ,reply_markup =reply_markup ,parse_mode =parse_mode )
        refs .append ({"chat_id":ORDERS_GROUP_ID ,"message_id":msg .message_id })
        if reply_markup :

            try :
                await context .bot .pin_chat_message (
                chat_id =ORDERS_GROUP_ID ,message_id =msg .message_id ,disable_notification =True
                )
            except Exception :
                logging .exception ("خطا در پین کردن پیام سفارش توی گروه")
    except Exception :
        logging .exception ("خطا در ارسال سفارش به گروه")

    if order_id is not None and order_id in ORDERS :
        ORDERS [order_id ]["notify_refs"]=refs
        ORDERS [order_id ]["notify_text"]=text

async def unpin_topup_receipt (context :ContextTypes .DEFAULT_TYPE ,req :dict )->None :
    group_msg =(req or {}).get ("group_msg")
    if not group_msg :
        return
    try :
        await context .bot .unpin_chat_message (
        chat_id =group_msg ["chat_id"],message_id =group_msg ["message_id"]
        )
    except Exception :
        logging .exception ("خطا در آنپین کردن رسید توی گروه")

async def register_user_and_referral (uid :int ,context :ContextTypes .DEFAULT_TYPE )->None :
    get_user (uid )
    ref_id =PENDING_REFERRALS .pop (uid ,None )
    if ref_id and ref_id !=uid and not USERS [uid ].get ("referrer_id"):
        USERS [uid ]["referrer_id"]=ref_id
        referrer =get_user (ref_id )
        referrer ["referrals"]+=1
        point_awarded =False
        if REFERRAL_POINTS_ENABLED :
            referrer ["score"]+=1
            point_awarded =True
        invited_name =USER_NAMES .get (uid ,"یک کاربر جدید")
        save_data ()

async def register_affiliate_and_track (uid :int ,context :ContextTypes .DEFAULT_TYPE )->None :


    get_user (uid )
    aff_id =PENDING_AFFILIATES .pop (uid ,None )
    if aff_id and aff_id !=uid and not USERS [uid ].get ("affiliate_of"):
        USERS [uid ]["affiliate_of"]=aff_id
        stats =get_affiliate_stats (aff_id )
        stats ["invited"]+=1
        save_data ()

def fmt (n :int )->str :
    return f"{n :,}"

def marketapp_error_from_response (resp_data :dict ):







    if not isinstance (resp_data ,dict ):
        return None
    for key in ("error","errors"):
        val =resp_data .get (key )
        if val :
            return str (val )[:300 ]
    if resp_data .get ("success")is False or resp_data .get ("ok")is False :
        return str (resp_data .get ("message")or resp_data .get ("detail")or resp_data )[:300 ]
    status =str (resp_data .get ("status")or "").lower ()
    if status in ("error","failed","fail","failure"):
        return str (resp_data .get ("message")or resp_data .get ("detail")or resp_data )[:300 ]
    return None

async def buy_stars_market (username :str ,quantity :int ):













    if not HAS_HTTPX :
        return False ,"httpx نصب نیست",[]
    clean_username =(username or "").lstrip ("@").strip ()
    if not clean_username :
        return False ,"یوزرنیم خالیه",[]
    try :
        async with httpx .AsyncClient (timeout =25 )as client :
            r =await client .post (
            MARKETAPP_API_URL ,
            headers ={
            "accept":"application/json",
            "Authorization":MARKETAPP_API_TOKEN ,
            "Content-Type":"application/json",
            },
            json ={
            "username":clean_username ,
            "quantity":quantity ,
            "currency":MARKETAPP_CURRENCY ,
            },
            )
        if r .status_code !=200 :
            return False ,f"کد {r .status_code }: {r .text [:200 ]}",[]

        resp_data =r .json ()
        tx =resp_data .get ("transaction")
        if not tx :
            err =marketapp_error_from_response (resp_data )
            if err :
                logging .warning (f"مارکت‌اپ خطا برگردوند (بدون transaction) برای خرید استارز {clean_username }: {resp_data }")
                return False ,f"مارکت‌اپ خطا داد: {err }",[]

            logging .info (f"خرید استارز موفق (بدون نیاز به تایید): {quantity } برای {clean_username } | جواب خام: {resp_data }")
            return True ,"",[]



        auto_ok ,auto_err =await auto_sign_and_send_tx (tx )
        if auto_ok :
            logging .info (f"تراکنش TON کاملاً خودکار امضا و ارسال شد: {quantity } استارز برای {clean_username }")
            return True ,"",[]

        logging .warning (f"امضای خودکار انجام نشد ({auto_err })؛ برمی‌گردیم به تایید دستی ادمین.")
        confirm_links =build_ton_transfer_links (tx )
        logging .info (f"جواب خام مارکت‌اپ (نیاز به تایید دستی): {resp_data }")
        msg =f"نیاز به تایید دستی ادمین ({auto_err })."
        logging .info (f"سفارش استارز ثبت شد، منتظر تایید دستی ادمین: {quantity } برای {clean_username }")
        return False ,msg ,confirm_links
    except Exception as e :
        logging .exception ("خطا در خرید استارز از مارکت‌اپ")
        return False ,str (e ),[]

async def buy_premium_market (username :str ,months :int ):





    if not HAS_HTTPX :
        return False ,"httpx نصب نیست",[]
    clean_username =(username or "").lstrip ("@").strip ()
    if not clean_username :
        return False ,"یوزرنیم خالیه",[]
    try :
        async with httpx .AsyncClient (timeout =25 )as client :
            r =await client .post (
            MARKETAPP_PREMIUM_API_URL ,
            headers ={
            "accept":"application/json",
            "Authorization":MARKETAPP_API_TOKEN ,
            "Content-Type":"application/json",
            },
            json ={
            "username":clean_username ,
            "months":months ,
            "currency":MARKETAPP_CURRENCY ,
            },
            )
        if r .status_code !=200 :
            return False ,f"کد {r .status_code }: {r .text [:200 ]}",[]

        resp_data =r .json ()
        tx =resp_data .get ("transaction")
        if not tx :
            err =marketapp_error_from_response (resp_data )
            if err :
                logging .warning (f"مارکت‌اپ خطا برگردوند (بدون transaction) برای خرید پرمیوم {clean_username }: {resp_data }")
                return False ,f"مارکت‌اپ خطا داد: {err }",[]
            logging .info (f"خرید پرمیوم موفق (بدون نیاز به تایید): {months } ماهه برای {clean_username } | جواب خام: {resp_data }")
            return True ,"",[]

        auto_ok ,auto_err =await auto_sign_and_send_tx (tx )
        if auto_ok :
            logging .info (f"تراکنش TON کاملاً خودکار امضا و ارسال شد: پرمیوم {months } ماهه برای {clean_username }")
            return True ,"",[]

        logging .warning (f"امضای خودکار انجام نشد ({auto_err })؛ برمی‌گردیم به تایید دستی ادمین.")
        confirm_links =build_ton_transfer_links (tx )
        logging .info (f"جواب خام مارکت‌اپ (نیاز به تایید دستی): {resp_data }")
        msg =f"نیاز به تایید دستی ادمین ({auto_err })."
        logging .info (f"سفارش پرمیوم ثبت شد، منتظر تایید دستی ادمین: {months } ماهه برای {clean_username }")
        return False ,msg ,confirm_links
    except Exception as e :
        logging .exception ("خطا در خرید پرمیوم از مارکت‌اپ")
        return False ,str (e ),[]

async def buy_stars_giveaway_market (channel :str ,stars :int ):





    if not HAS_HTTPX :
        return False ,"httpx نصب نیست",[]
    clean_channel =(channel or "").lstrip ("@").strip ()
    if not clean_channel :
        return False ,"آیدی کانال خالیه",[]
    try :
        async with httpx .AsyncClient (timeout =25 )as client :
            r =await client .post (
            MARKETAPP_GIVEAWAY_API_URL ,
            headers ={
            "accept":"application/json",
            "Authorization":MARKETAPP_API_TOKEN ,
            "Content-Type":"application/json",
            },
            json ={
            "username":clean_channel ,
            "quantity":1 ,
            "stars":stars ,
            },
            )
        if r .status_code !=200 :
            return False ,f"کد {r .status_code }: {r .text [:200 ]}",[]

        resp_data =r .json ()
        tx =resp_data .get ("transaction")
        if not tx :
            err =marketapp_error_from_response (resp_data )
            if err :
                logging .warning (f"مارکت‌اپ خطا برگردوند (بدون transaction) برای گیو‌اوی {clean_channel }: {resp_data }")
                return False ,f"مارکت‌اپ خطا داد: {err }",[]
            logging .info (f"خرید گیو‌اوی موفق (بدون نیاز به تایید): {stars } استارز برای {clean_channel } | جواب خام: {resp_data }")
            return True ,"",[]

        auto_ok ,auto_err =await auto_sign_and_send_tx (tx )
        if auto_ok :
            logging .info (f"تراکنش TON کاملاً خودکار امضا و ارسال شد: گیو‌اوی {stars } استارز برای {clean_channel }")
            return True ,"",[]

        logging .warning (f"امضای خودکار انجام نشد ({auto_err })؛ برمی‌گردیم به تایید دستی ادمین.")
        confirm_links =build_ton_transfer_links (tx )
        logging .info (f"جواب خام مارکت‌اپ (نیاز به تایید دستی): {resp_data }")
        msg =f"نیاز به تایید دستی ادمین ({auto_err })."
        logging .info (f"سفارش گیو‌اوی ثبت شد، منتظر تایید دستی ادمین: {stars } استارز برای {clean_channel }")
        return False ,msg ,confirm_links
    except Exception as e :
        logging .exception ("خطا در خرید گیو‌اوی از مارکت‌اپ")
        return False ,str (e ),[]

async def buy_ton_balance_market (username :str ,amount :float ):








    if not HAS_HTTPX :
        return False ,"httpx نصب نیست",[],None
    clean_username =(username or "").lstrip ("@").strip ()
    if not clean_username :
        return False ,"یوزرنیم خالیه",[],None
    try :
        async with httpx .AsyncClient (timeout =25 )as client :
            r =await client .post (
            MARKETAPP_TOPUP_API_URL ,
            headers ={
            "accept":"application/json",
            "Authorization":MARKETAPP_API_TOKEN ,
            "Content-Type":"application/json",
            },
            json ={
            "username":clean_username ,
            "amount":amount ,
            },
            )
        if r .status_code !=200 :
            return False ,f"کد {r .status_code }: {r .text [:200 ]}",[],None

        resp_data =r .json ()
        tx =resp_data .get ("transaction")
        if not tx :
            err =marketapp_error_from_response (resp_data )
            if err :
                logging .warning (f"مارکت‌اپ خطا برگردوند (بدون transaction) برای شارژ تون بالانس {clean_username }: {resp_data }")
                return False ,f"مارکت‌اپ خطا داد: {err }",[],None
            logging .info (f"شارژ تون بالانس موفق (بدون نیاز به تایید): {amount } TON برای {clean_username } | جواب خام: {resp_data }")
            return True ,"",[],None

        messages =tx .get ("messages")or []
        dest_info =None
        if messages :
            first =messages [0 ]
            if first .get ("address")and first .get ("amount")is not None :
                dest_info ={"address":first ["address"],"amount":int (first ["amount"])}

        auto_ok ,auto_err =await auto_sign_and_send_tx (tx )
        if auto_ok :
            logging .info (f"تراکنش TON کاملاً خودکار امضا و ارسال شد: شارژ تون بالانس {amount } TON برای {clean_username }")
            return True ,"",[],dest_info

        logging .warning (f"امضای خودکار انجام نشد ({auto_err })؛ برمی‌گردیم به تایید دستی ادمین.")
        confirm_links =build_ton_transfer_links (tx )
        logging .info (f"جواب خام مارکت‌اپ (نیاز به تایید دستی): {resp_data }")
        msg =f"نیاز به تایید دستی ادمین ({auto_err })."
        logging .info (f"سفارش شارژ تون بالانس ثبت شد، منتظر تایید دستی ادمین: {amount } TON برای {clean_username }")
        return False ,msg ,confirm_links ,None
    except Exception as e :
        logging .exception ("خطا در شارژ تون بالانس از مارکت‌اپ")
        return False ,str (e ),[],None


async def auto_sign_and_send_tx (tx :dict ):







    if not HAS_TONUTILS or not WALLET_MNEMONIC :
        return False ,"امضای خودکار غیرفعاله (WALLET_MNEMONIC ست نشده یا tonutils نصب نیست)"

    messages =tx .get ("messages")or []
    if not messages :
        return False ,"تراکنش خام پیام نداشت"

    try :
        async with ToncenterClient (network =NetworkGlobalID .MAINNET ,api_key =TONCENTER_API_KEY )as client :
            wallet ,_pub_k ,_priv_k ,_mnemo =WalletV5R1 .from_mnemonic (client ,WALLET_MNEMONIC )

            for m in messages :
                to_addr =m .get ("address")
                amount =m .get ("amount")
                payload_b64 =m .get ("payload")
                if not to_addr or amount is None :
                    continue

                body =Cell .one_from_boc (payload_b64 )if payload_b64 else None

                await wallet .transfer (
                destination =to_addr ,
                amount =int (amount ),
                body =body ,
                )


                await asyncio .sleep (6 )

        logging .info (f"تراکنش‌های خودکار TON با موفقیت امضا و ارسال شدن ({len (messages )} پیام)")
        return True ,""
    except Exception as e :
        logging .exception ("خطا در امضای خودکار تراکنش TON با ولت W5")
        return False ,str (e )

def build_ton_transfer_links (tx :dict )->list [str ]:









    from urllib .parse import quote

    messages =tx .get ("messages")or []
    links =[]
    for m in messages :
        address =m .get ("address")
        amount =m .get ("amount")
        if not address or amount is None :
            continue
        link =f"ton://transfer/{address }?amount={amount }"
        payload =m .get ("payload")
        if payload :
            link +=f"&bin={quote (payload ,safe ='')}"
        links .append (link )
    return links


async def auto_send_ton_order (order :dict ):












    if not HAS_TONUTILS or not WALLET_MNEMONIC :
        return False ,f"\n{custom_emoji ('⚠️',"Paste Here")} امضای خودکار غیرفعاله؛ دستی بفرست."

    wallet_address =(order .get ("wallet")or "").strip ()
    amount_ton =order .get ("amount",0 )or 0
    if not wallet_address or amount_ton <=0 :
        return False ,f"\n{custom_emoji ('🚫',"Paste Here")} آدرس ولت یا مقدار سفارش نامعتبره."

    memo =(order .get ("memo")or "").strip ()
    comment =memo if memo and memo !="ندارد"else None
    nano_amount =int (round (amount_ton *1_000_000_000 ))

    try :
        async with ToncenterClient (network =NetworkGlobalID .MAINNET ,api_key =TONCENTER_API_KEY )as client :
            wallet ,_pub_k ,_priv_k ,_mnemo =WalletV5R1 .from_mnemonic (client ,WALLET_MNEMONIC )

            body =None
            if comment :



                try :
                    from pytoniq_core import begin_cell
                    body =begin_cell ().store_uint (0 ,32 ).store_string (comment ).end_cell ()
                except Exception :
                    logging .exception ("ساخت کامنت TON شکست خورد؛ بدون کامنت ارسال می‌شه")
                    body =None

            await wallet .transfer (
            destination =wallet_address ,
            amount =nano_amount ,
            body =body ,
            )

            await asyncio .sleep (6 )

        logging .info (f"سفارش خرید TON کاملاً خودکار ارسال شد: {amount_ton } TON به {wallet_address }")
        return True ,""
    except Exception as e :
        logging .exception ("خطا در ارسال خودکار TON برای سفارش خرید ارز تون")
        return False ,f"\n{custom_emoji ('⚠️',"Paste Here")} ارسال خودکار ناموفق بود؛ دستی بفرست."


def today_str ()->str :
    return datetime .now (TEHRAN_TZ ).strftime ("%Y-%m-%d")

def apply_referral_commission (buyer_id :int ,price :int )->None :
    if price <=0 :
        return
    buyer =get_user (buyer_id )
    referrer_id =buyer .get ("referrer_id")
    if not referrer_id :
        return
    commission =round (price *REFERRAL_COMMISSION_PERCENT /100 )
    if commission <=0 :
        return
    referrer =get_user (referrer_id )
    referrer ["discount_balance"]+=commission

def apply_affiliate_commission (order_id :str )->None :


    order =ORDERS .get (order_id )
    if not order or order .get ("affiliate_paid"):
        return
    buyer_id =order .get ("user_id")
    if not buyer_id :
        return
    buyer =get_user (buyer_id )
    aff_id =buyer .get ("affiliate_of")
    if not aff_id or aff_id ==buyer_id :
        return
    profit =order .get ("profit",0 )
    if profit <=0 :
        return
    commission =round (profit *AFFILIATE_COMMISSION_PERCENT /100 )
    order ["affiliate_paid"]=True
    if commission <=0 :
        return
    stats =get_affiliate_stats (aff_id )
    stats ["wallet"]+=commission
    stats ["purchases"]+=1
    stats ["total_commission"]+=commission
    stats ["history"].append ({
    "order_id":order_id ,
    "buyer_id":buyer_id ,
    "profit":profit ,
    "amount":commission ,
    "ts":time .time (),
    })
    stats ["history"]=stats ["history"][-100 :]

def compute_final_price (order :dict ,user_id :int )->int :
    price =order .get ("price",0 )
    if order .get ("discount_applied"):
        disc_balance =get_user (user_id )["discount_balance"]
        return max (price -min (disc_balance ,price ),0 )
    return price

def consume_discount_if_applied (order :dict ,user_id :int )->None :
    if order .get ("discount_applied"):
        price =order .get ("price",0 )
        u =get_user (user_id )
        used =min (u ["discount_balance"],price )
        u ["discount_balance"]-=used

def new_id ()->str :
    return str (random .randint (1000000 ,9999999 ))

def new_req_id ()->str :
    return str (next (_counter ))

def save_data ()->None :
    data ={
    "users":{str (k ):v for k ,v in USERS .items ()},
    "user_names":{str (k ):v for k ,v in USER_NAMES .items ()},
    "username_to_id":USERNAME_TO_ID ,
    "orders":ORDERS ,
    "order_log":ORDER_LOG ,
    "topup_requests":TOPUP_REQUESTS ,
    "card_verification_requests":CARD_VERIFICATION_REQUESTS ,
    "topup_log":TOPUP_LOG ,
    "pending_referrals":{str (k ):v for k ,v in PENDING_REFERRALS .items ()},
    "pending_affiliates":{str (k ):v for k ,v in PENDING_AFFILIATES .items ()},
    "affiliates":{str (k ):v for k ,v in AFFILIATES .items ()},
    "affiliate_commission_percent":AFFILIATE_COMMISSION_PERCENT ,
    "support_tickets":SUPPORT_TICKETS ,
    "bot_enabled":BOT_ENABLED ,
    "referral_points_enabled":REFERRAL_POINTS_ENABLED ,
    "stars_price":STARS_PRICE ,
    "ton_price":TON_PRICE ,
    "premium_prices":PREMIUM_PRICES ,
    "gifts_prices":{k :v ["price"]for k ,v in GIFTS .items ()},
    "profit_percent":PROFIT_PERCENT ,
    "base_ton_price":BASE_TON_PRICE ,
    "base_stars_price":BASE_STARS_PRICE ,
    "base_premium_prices":BASE_PREMIUM_PRICES ,
    "discount_codes":DISCOUNT_CODES ,
    "gift_codes":GIFT_CODES ,
    "tether_price":TETHER_PRICE ,
    "used_ton_tx_hashes":list (USED_TON_TX_HASHES ),
    "blocked_users":list (BLOCKED_USERS ),
    }
    try :
        tmp =DATA_FILE +".tmp"
        with open (tmp ,"w",encoding ="utf-8")as f :
            json .dump (data ,f ,ensure_ascii =False ,indent =2 )
        os .replace (tmp ,DATA_FILE )
    except Exception :
        logging .exception ("خطا در ذخیره داده‌ها")

def load_data ()->None :
    global BOT_ENABLED ,REFERRAL_POINTS_ENABLED ,STARS_PRICE ,TON_PRICE
    global BASE_TON_PRICE ,BASE_STARS_PRICE ,TETHER_PRICE ,AFFILIATE_COMMISSION_PERCENT
    if not os .path .exists (DATA_FILE ):
        logging .info ("فایل داده یافت نشد؛ با تنظیمات پیش‌فرض شروع می‌شه.")
        return
    try :
        with open (DATA_FILE ,"r",encoding ="utf-8")as f :
            data =json .load (f )

        for k ,v in data .get ("users",{}).items ():
            USERS [int (k )]=v

        for k ,v in data .get ("user_names",{}).items ():
            USER_NAMES [int (k )]=v

        USERNAME_TO_ID .update (data .get ("username_to_id",{}))

        ORDERS .update (data .get ("orders",{}))
        ORDER_LOG .extend (data .get ("order_log",[]))
        TOPUP_REQUESTS .update (data .get ("topup_requests",{}))
        CARD_VERIFICATION_REQUESTS .update (data .get ("card_verification_requests",{}))
        TOPUP_LOG .extend (data .get ("topup_log",[]))
        SUPPORT_TICKETS .update (data .get ("support_tickets",{}))

        for k ,v in data .get ("pending_referrals",{}).items ():
            PENDING_REFERRALS [int (k )]=v

        for k ,v in data .get ("pending_affiliates",{}).items ():
            PENDING_AFFILIATES [int (k )]=v

        for k ,v in data .get ("affiliates",{}).items ():
            AFFILIATES [int (k )]=v

        AFFILIATE_COMMISSION_PERCENT =data .get ("affiliate_commission_percent",AFFILIATE_COMMISSION_PERCENT )

        BOT_ENABLED =data .get ("bot_enabled",True )
        REFERRAL_POINTS_ENABLED =data .get ("referral_points_enabled",False )
        STARS_PRICE =data .get ("stars_price",STARS_PRICE )
        TON_PRICE =data .get ("ton_price",TON_PRICE )
        PREMIUM_PRICES .update (data .get ("premium_prices",{}))
        PROFIT_PERCENT .update (data .get ("profit_percent",{}))
        BASE_TON_PRICE =data .get ("base_ton_price",BASE_TON_PRICE )
        BASE_STARS_PRICE =data .get ("base_stars_price",BASE_STARS_PRICE )
        TETHER_PRICE =data .get ("tether_price",TETHER_PRICE )
        BASE_PREMIUM_PRICES .update (data .get ("base_premium_prices",{}))
        recalc_prices ()

        for key ,price in data .get ("gifts_prices",{}).items ():
            if key in GIFTS :
                GIFTS [key ]["price"]=price

        DISCOUNT_CODES .update (data .get ("discount_codes",{}))
        GIFT_CODES .update (data .get ("gift_codes",{}))
        USED_TON_TX_HASHES .update (data .get ("used_ton_tx_hashes",[]))
        BLOCKED_USERS .update (int (uid )for uid in data .get ("blocked_users",[]))


        logged_ids ={e .get ("order_id")for e in ORDER_LOG }
        for oid ,o in ORDERS .items ():
            if oid not in logged_ids :
                o .setdefault ("profit",order_profit_amount (o .get ("type",""),o .get ("price",0 )))
                log_order (oid ,o )

        logging .info (
        f"داده‌ها بارگذاری شد: {len (USERS )} کاربر، {len (ORDERS )} سفارش"
        )
    except Exception :
        logging .exception ("خطا در بارگذاری داده‌ها — با تنظیمات پیش‌فرض شروع می‌شه")

BUTTON_STICKERS =[]
async def send_random_button_sticker (context :ContextTypes .DEFAULT_TYPE ,chat_id :int )->None :
    try :
        await context .bot .send_sticker (chat_id ,random .choice (BUTTON_STICKERS ))
    except Exception :
        logging .exception ("خطا در ارسال استیکر تصادفی قبل از پاسخ دکمه")

async def is_member (context :ContextTypes .DEFAULT_TYPE ,user_id :int )->bool :

    for channel in FORCE_JOIN_CHANNELS :
        try :
            member =await context .bot .get_chat_member (f"@{channel }",user_id )
            if member .status not in ("member","administrator","creator"):
                return False
        except TelegramError as e :
            logging .warning (
            f"{custom_emoji ('⚠️',"Paste Here")} is_member failed (ربات احتمالا ادمین @{channel } نیست): {e }"
            )

            continue
    return True

def persian_now_str ()->str :
    if HAS_JDATETIME :
        now =jdatetime .datetime .now ()
    else :
        now =datetime .now ()
    return now .strftime ("%Y-%m-%d     %H:%M:%S")

WELCOME_TEXT =(
f"{custom_emoji ('🥇',"Paste Here")} <b>به فروشگاه Paste Here خوش اومدی!</b> {custom_emoji ('🥇',"Paste Here")}\n\n"
f"{custom_emoji ('🥇',"Paste Here")} اینجا مرجع خرید استارز و پرمیوم تلگرامی، با بهترین قیمت بازار، بالاترین سرعت انجام و پشتیبانی همیشه آنلاین در کنارتیم {custom_emoji ('🥇',"Paste Here")}\n\n"
f"{custom_emoji ('🥇',"Paste Here")} <b>خدماتی که ارائه می‌دیم:</b>\n\n"
f"• {custom_emoji ('🥇',"Paste Here")} استارز تلگرام\n"
f"• {custom_emoji ('🥇',"Paste Here")} پرمیوم تلگرام\n"
f"• {custom_emoji ('🥇',"Paste Here")} گیفت‌های استارزی\n"
f"• {custom_emoji ('🥇',"Paste Here")} خرید ارز دیجیتال TON\n\n"
f"{custom_emoji ('🥇',"Paste Here")} برای شروع، کافیه یکی از گزینه‌های منوی پایین رو انتخاب کنی 👇"
)

TERMS_TEXT =(
f"{custom_emoji ('🥇',"Paste Here")} <b>تأیید شرایط پرداخت</b> {custom_emoji ('🥇',"Paste Here")}\n\n"
f"{custom_emoji ('🥇',"Paste Here")} پیش از ادامه، لطفاً چند نکته کوتاه زیر رو با دقت بخون:\n\n"
f"{custom_emoji ('1️⃣',"Paste Here")} پرداخت باید صرفاً با کارت بانکی متعلق به خود شما انجام بشه.\n"
f"{custom_emoji ('2️⃣',"Paste Here")} انجام پرداخت با آگاهی و رضایت کامل شماست.\n"
f"{custom_emoji ('3️⃣',"Paste Here")} استفاده از کارت‌های غیرمجاز یا متعلق به دیگران ممنوعه و مسئولیتش کاملاً با پرداخت‌کننده‌ست.\n"
f"{custom_emoji ('4️⃣',"Paste Here")} این سامانه فقط ارائه‌دهنده‌ی خدماته و هیچ دخالتی توی فرآیند بانکی نداره.\n"
f"{custom_emoji ('5️⃣',"Paste Here")} اطلاعات تراکنش‌ها برای بررسی، مستندسازی و پیگیری‌های احتمالی نگهداری می‌شه.\n\n"
f"{custom_emoji ('✅',"Paste Here")} با زدن دکمه «تأیید و ادامه»، یعنی با این شرایط موافقی."
)

PRODUCT_TEXT =(
f"{custom_emoji ('🥇',"Paste Here")} <b>وقتشه محصول موردنظرت رو انتخاب کنی!</b>\n\n"
f"{custom_emoji ('🥇',"Paste Here")} همه‌ی سفارش‌ها با بالاترین سرعت ممکن و همراه با پشتیبانی کامل انجام می‌شن، تا یه خرید مطمئن و بی‌دغدغه داشته باشی {custom_emoji ('🥇',"Paste Here")}\n\n"
f"{custom_emoji ('🥇',"Paste Here")} از لیست زیر، گزینه‌ای که می‌خوای رو انتخاب کن:"
)

PREMIUM_TEXT =(
f"{custom_emoji ('🥇',"Paste Here")} <b>ارتقا به تلگرام پرمیوم</b> {custom_emoji ('🥇',"Paste Here")}\n"
f"<b>با فعال‌سازی پرمیوم، تجربه‌ای حرفه‌ای‌تر، کامل‌تر و لذت‌بخش‌تر از تلگرام داشته باش!</b> {custom_emoji ('🥇',"Paste Here")}\n\n"
f"{custom_emoji ('🥇',"Paste Here")} <b>امکانات ویژه‌ی پرمیوم:</b>\n"
f"• {custom_emoji ('🥇',"Paste Here")} ارسال فایل‌های حجیم تا ۲ گیگابایت\n"
f"• {custom_emoji ('🥇',"Paste Here")} دسترسی به استیکرها و ری‌اکشن‌های اختصاصی پرمیوم\n"
f"• {custom_emoji ('🥇',"Paste Here")} جستجوی پیشرفته‌تر داخل چت‌ها و کانال‌ها\n"
f"• {custom_emoji ('🥇',"Paste Here")} مشاهده‌ی آمار دقیق فعالیت‌ها و پیام‌ها\n"
f"• {custom_emoji ('🥇',"Paste Here")} ابزارهای کاربردی بیشتر برای مدیریت بهتر اکانت\n\n"
f"{custom_emoji ('🥇',"Paste Here")} <b>فعال‌سازی کاملاً قانونی و سریع انجام می‌شه، بدون نیاز به دسترسی به اکانتت — فقط با یوزرنیمت.</b>\n\n"
f"{custom_emoji ('🥇',"Paste Here")} <b>حالا کدوم پلن رو می‌پسندی؟</b>"
)

GIVEAWAY_TEXT =(
f"{custom_emoji ('🥇',"Paste Here")} <b>وقت یه حرکت جذاب برای رشد کانالته!</b> {custom_emoji ('🥇',"Paste Here")}\n\n"
f"{custom_emoji ('🥇',"Paste Here")} <b>گیو‌اوی استارزی دقیقاً چیه؟</b>\n"
"یه قرعه‌کشی داخل کانالته که اعضا توش شرکت می‌کنن و در نهایت یک یا چند نفر برنده‌ی جایزه می‌شن.\n"
f"این کار باعث می‌شه کانالت خیلی بیشتر دیده بشه و اعضا فعال‌تر و درگیرتر بشن {custom_emoji ('🥇',"Paste Here")}\n\n"
"<b>مزیت‌ها:</b>\n"
f"• {custom_emoji ('🥇',"Paste Here")} بالا رفتن تعامل و فعالیت اعضا\n"
f"• {custom_emoji ('🥇',"Paste Here")} جذب کاربرهای جدید و واقعی\n"
f"• {custom_emoji ('🥇',"Paste Here")} ایجاد هیجان و درگیر کردن مخاطب‌ها\n"
f"• {custom_emoji ('🥇',"Paste Here")} کمک به رشد سریع‌تر کانال\n"
f"• {custom_emoji ('🥇',"Paste Here")} اجرا و راه‌اندازی سریع، همراه با پشتیبانی کامل\n\n"
f"{custom_emoji ('🥇',"Paste Here")} حالا پلن موردنظرت رو انتخاب کن:"
)

GIVEAWAY_ASK_CHANNEL_TEXT =(
f"{custom_emoji ('🥇',"Paste Here")} <b>انتخاب کانال برای گیو‌اوی</b> {custom_emoji ('🥇',"Paste Here")}\n\n"
f"{custom_emoji ('🥇',"Paste Here")} <b>لطفاً آیدی کانالی که می‌خوای گیو‌اوی روش فعال بشه رو ارسال کن</b> {custom_emoji ('👇',"Paste Here")}\n\n"
f"{custom_emoji ('🥇',"Paste Here")} <b>بعد از ثبت سفارش، امکانات گیو‌اوی به کانالت اضافه می‌شه و می‌تونی از بخش Boost داخل تنظیمات کانال بهش دسترسی داشته باشی.</b>\n\n"
f"{custom_emoji ('🥇',"Paste Here")} <b>توجه: تنظیم جزئیات گیو‌اوی مثل زمان‌بندی و انتخاب برنده، کاملاً از داخل تنظیمات خود کانال و توسط خودت انجام می‌شه.</b>\n\n"
f"{custom_emoji ('🥇',"Paste Here")} <b>نمونه:</b>\n@Paste Here"
)



ASK_USERNAME_TEXT =(
f"{custom_emoji ('📎',"Paste Here")} <b>انتخاب اکانت دریافت‌کننده</b>\n\n"
f"{custom_emoji ('✅',"Paste Here")} اگه قصد خرید برای اکانت خودت رو داری، روی دکمه «برای خودم» بزن.\n\n"
f"{custom_emoji ('✅',"Paste Here")} اگه می‌خوای برای شخص دیگه‌ای خرید کنی، یوزرنیم تلگرامش رو همراه با علامت @ ارسال کن.\n\n"
"نمونه‌ی درست و غلط:\n"
f"{custom_emoji ('✅',"Paste Here")} @Paste Here\n"
f"{custom_emoji ('😭',"Paste Here")} Paste Here"
)

STARS_ASK_USERNAME_TEXT =(
f"{custom_emoji ('🥇',"Paste Here")} لطفاً یوزرنیم اکانتی که می‌خوای براش استارز بخری رو ارسال کن:"
)

CANCELLED_TEXT =(
f"{custom_emoji ('🥇',"Paste Here")} سفارشت لغو شد {custom_emoji ('🥇',"Paste Here")}\n\n"
f"هر وقت خواستی دوباره خرید کنی، از منوی اصلی گزینه «{custom_emoji ('🥇',"Paste Here")} ثبت سفارش» رو بزن {custom_emoji ('🥇',"Paste Here")}"
)

TON_BUY_TEXT =(
f"<b>{custom_emoji ('🥇',"Paste Here")} سفارش خرید تون (TON)</b>\n\n"
f"{custom_emoji ('🥇',"Paste Here")} با تهیه‌ی ارز TON می‌تونی دارایی دیجیتالت رو مستقیماً داخل کیف پول شخصی خودت دریافت و مدیریت کنی\n\n"
f"<b>مزایا:</b>\n"
f"• {custom_emoji ('🥇',"Paste Here")} انتقال مستقیم به ولت شخصی شما\n"
f"• {custom_emoji ('🥇',"Paste Here")} انجام امن و قابل‌اطمینان\n"
f"• {custom_emoji ('🥇',"Paste Here")} پردازش سریع تراکنش‌ها\n\n"
f"{custom_emoji ('🥇',"Paste Here")} قیمت هر واحد TON: <b>{fmt (TON_PRICE )}</b> تومان\n"
f"{custom_emoji ('🥇',"Paste Here")} حداقل مقدار سفارش: <b>{MIN_TON }</b> TON\n\n"
f"{custom_emoji ('🥇',"Paste Here")} لطفاً مقدار TON موردنظرت رو وارد کن"
)

TON_WALLET_TEXT =(
f"{custom_emoji ('🥇',"Paste Here")} <b>آدرس ولت TON</b>\n\n"
f"{custom_emoji ('🥇',"Paste Here")} <b>چند نکته‌ی مهم قبل از ارسال آدرس:</b>\n\n"
f"{custom_emoji ('🔴',"Paste Here")} آدرس باید مخصوص شبکه‌ی <b>TON</b> باشه.\n"
f"{custom_emoji ('🔴',"Paste Here")} آدرس رو کامل و <b>بدون فاصله یا تغییر</b> ارسال کن.\n"
f"{custom_emoji ('🔴',"Paste Here")} <b>مسئولیت درست بودن آدرس واردشده با خودته.</b>\n\n"
f"{custom_emoji ('🥇',"Paste Here")} <b>نمونه‌ی فرمت آدرس ولت TON:</b>\n"
"UQ….................…xY\n"
"یا\n"
"EQ….................…9K\n\n"
f"{custom_emoji ('🥇',"Paste Here")} <b>حالا لطفاً آدرس ولت TON خودت رو بفرست:</b>"
)

TON_MEMO_QUESTION_TEXT =(
f"{custom_emoji ('🥇',"Paste Here")} آدرس ولتت با موفقیت ثبت شد!\n\n"
f"{custom_emoji ('🥇',"Paste Here")} یه سوال مهم داریم:\n\n"
"بعضی ولت‌های TON برای دریافت درستِ ارز، به یه کامنت (ممو) نیاز دارن "
"تا واریز دقیقاً به همون ولت بره و گم نشه.\n\n"
f"{custom_emoji ('⭐',"Paste Here")} ولت شما کامنت/ممو داره؟\n"
"• اگه داره، روی «بله، کامنت دارم» بزن و متنش رو بفرست\n"
"• اگه نداره یا مطمئن نیستی، روی «رد کردن» بزن"
)

TONBAL_BUY_TEXT =(
f"<b>{custom_emoji ('🥇',"Paste Here")} افزایش موجودی تون (TON Balance)</b>\n\n"
f"{custom_emoji ('🥇',"Paste Here")} با شارژ کردن تون بالانس، می‌تونی موجودی حساب فرگمنت خودت رو افزایش بدی و به‌راحتی از مارکت تلگرام برای خرید گیفت (NFT) و خدمات مختلف استفاده کنی\n\n"
f"<b>مزایا:</b>\n"
f"• {custom_emoji ('🥇',"Paste Here")} افزایش موجودی حساب تون شما\n"
f"• {custom_emoji ('🥇',"Paste Here")} امکان خرید گیفت و سرویس‌های مختلف بدون محدودیت\n"
f"• {custom_emoji ('🥇',"Paste Here")} انجام کاملاً امن و مطمئن\n"
f"• {custom_emoji ('🥇',"Paste Here")} بدون نیاز به ورود به اکانت، فقط با آیدی تلگرام\n\n"
f"{custom_emoji ('🥇',"Paste Here")} قیمت هر واحد TON: <b>{fmt (TON_PRICE )}</b> تومان\n"
f"{custom_emoji ('🥇',"Paste Here")} حداقل سفارش: <b>{MIN_TON }</b> TON\n\n"
f"{custom_emoji ('🥇',"Paste Here")} لطفاً تعداد TON موردنظرت رو به‌صورت عدد وارد کن"
)

TONBAL_ASK_USERNAME_TEXT =(
f"{custom_emoji ('🥇',"Paste Here")} لطفاً یوزرنیم اکانتی که می‌خوای براش شارژ تون بالانس بخری رو ارسال کن:"
)

TON_MEMO_INPUT_TEXT =(
f"{custom_emoji ('🥇',"Paste Here")} <b>ارسال کامنت/ممو ولت</b>\n\n"
f"{custom_emoji ('🥇',"Paste Here")} لطفاً <b>متن کامنت (ممو)</b> ولت TON‌ت رو همینجا بفرست "
"تا دقیقاً همون برای واریز استفاده بشه."
)

WALLET_INCREASE_TEXT =(
f"{custom_emoji ('🥇',"Paste Here")} <b>افزایش موجودی کیف پول</b>\n\n"
"برای استفاده از خدمات ربات، اول کیف پولت رو شارژ کن؛ این کار فقط چند لحظه زمان می‌بره.\n\n"
f"{custom_emoji ('🥇',"Paste Here")} <b>واریز کارت‌به‌کارت</b> — بعد از تأیید پرداخت توسط پشتیبانی، موجودیت شارژ می‌شه.\n\n"
f"{custom_emoji ('🥇',"Paste Here")} <b>واریز ارز دیجیتال</b> — بعد از تأیید پرداخت توسط پشتیبانی، موجودیت شارژ می‌شه.\n\n"
f"{custom_emoji ('✅',"Paste Here")} بعد از شارژ، بدون هیچ محدودیتی می‌تونی از تمام امکانات ربات استفاده کنی."
)

CRYPTO_TOPUP_WELCOME_TEXT =(
f"{custom_emoji ('🥇',"Paste Here")} <b>به بخش شارژ حساب با ارز دیجیتال خوش اومدی!</b> {custom_emoji ('🥇',"Paste Here")}\n\n"
f"{custom_emoji ('🥇',"Paste Here")} لطفاً <b>مبلغ موردنظرت برای شارژ حساب</b> رو وارد کن. (مبلغ رو فقط به تومان و بدون جداکننده ارسال کن.)\n"
f"{custom_emoji ('🥇',"Paste Here")} 230000\n"
f"{custom_emoji ('🥇',"Paste Here")} 235,831\n"
f"{custom_emoji ('🥇',"Paste Here")} 150.300\n"
f"{custom_emoji ('🥇',"Paste Here")} <b>نکات مهم:</b>\n"
"• مبلغ رو دقیقاً مطابق فاکتور وارد کن.\n"
"• از ویرگول (,) یا نقطه (.) استفاده نکن.\n"
"• بعد از ثبت مبلغ، آدرس کیف پول و اطلاعات پرداخت بهت نمایش داده می‌شه.\n"
f"{custom_emoji ('🥇',"Paste Here")} بعد از تکمیل و تأیید پرداخت، موجودی حسابت به‌صورت خودکار، سریع و امن شارژ می‌شه {custom_emoji ('🥇',"Paste Here")}"
)

RECEIPT_PROMPT_TEXT =(
f"{custom_emoji ('‼️',"Paste Here")} <b>ارسال رسید پرداخت</b>\n\n"
"لطفاً رسید پرداختت رو به‌صورت عکس ارسال کن.\n\n"
f"{custom_emoji ('📸',"Paste Here")} به‌محض ارسال تصویر رسید، درخواستت برای بررسی ثبت می‌شه."
)

RECEIPT_SENT_TEXT =(
f"{custom_emoji ('🌐',"Paste Here")} درخواست افزایش موجودیت با موفقیت ثبت شد\n\n"
"بعد از تأیید نهایی توسط ادمین، حسابت به همون مبلغی که تعیین کردی شارژ می‌شه."
)

STARS_BUY_TEXT =(
f"{custom_emoji ('🥇',"Paste Here")} <b>وقتشه با استارز تلگرام بدرخشی!</b> {custom_emoji ('🥇',"Paste Here")}\n\n"
f"{custom_emoji ('🥇',"Paste Here")} <b>استارز دقیقاً به چه دردی می‌خوره؟</b>\n"
f"{custom_emoji ('🥇',"Paste Here")} فعال کردن ری‌اکشن‌های استارزی داخل چت‌ها\n"
f"{custom_emoji ('🥇',"Paste Here")} خرید یا تمدید تلگرام پرمیوم\n"
f"{custom_emoji ('🥇',"Paste Here")} پرداخت هزینه‌ی تبلیغات برای کانال یا ربات\n"
f"{custom_emoji ('🥇',"Paste Here")} استفاده در پرداخت‌های داخل برنامه و مینی‌اپ‌ها\n"
f"{custom_emoji ('🥇',"Paste Here")} سفارش‌ها خیلی سریع، معمولاً زیر ۲ دقیقه، همراه با پشتیبانی کامل و آنلاین انجام می‌شن\n\n"
f"{custom_emoji ('🥇',"Paste Here")} <b>حداقل سفارش: {STARS_MIN } استارز</b>\n\n"
f"{custom_emoji ('🥇',"Paste Here")} <b>لطفاً تعداد استارزی که می‌خوای رو ارسال کن</b> {custom_emoji ('👇',"Paste Here")}"
)

STARS_MIN_ERROR_TEXT =(
f"{custom_emoji ('‼️',"Paste Here")} حداقل تعداد استارز برای خرید <b>{STARS_MIN }</b> عدده، یه عدد بزرگ‌تر یا مساوی همین رو بفرست."
)

STARS_NO_BALANCE_TEXT =f"موجودیت برای این خرید کافی نیست {custom_emoji ('😭',"Paste Here")}"

STARS_BALANCE_NOT_ENOUGH_TEXT =f"موجودیت برای این خرید کافی نیست {custom_emoji ('😭',"Paste Here")}"

def stars_by_balance_text (count :int ,price :int )->str :
    return (
    f"{custom_emoji ('🥇',"Paste Here")} با موجودی فعلیت می‌تونی <b>{count }</b> استارز بخری\n"
    f"{custom_emoji ('💵',"Paste Here")} مبلغ قابل پرداخت: <b>{fmt (price )}</b> تومان\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} حالا لطفاً یوزرنیم اکانتی که می‌خوای استارز براش بخری رو ارسال کن:"
    )

GIFT_LIST_TEXT =(
f"{custom_emoji ('🥇',"Paste Here")} <b>هدیه دادن گیفت، یه تجربه‌ی خاص در تلگرام</b> {custom_emoji ('🥇',"Paste Here")}\n\n"
f"{custom_emoji ('🥇',"Paste Here")} با گیفت‌های استارزی می‌تونی دوستان، خانواده یا عزیزات رو شگفت‌زده کنی!\n\n"
f"{custom_emoji ('🥇',"Paste Here")} <b>مزایای گیفت‌های استارزی:</b>\n\n"
f"• {custom_emoji ('🥇',"Paste Here")} ارسال هدیه به دوستان و آشنایان برای سوپرایز کردنشون\n"
f"• {custom_emoji ('🥇',"Paste Here")} قابل نمایش روی پروفایل تلگرام\n\n"
f"{custom_emoji ('💱',"Paste Here")} لطفاً گیفت موردنظرت رو از لیست زیر انتخاب کن:"
)

GIFT_ASK_USERNAME_TEXT =(
f"{custom_emoji ('🥇',"Paste Here")} لطفاً یوزرنیم اکانتی که می‌خوای گیفت براش بخری رو ارسال کن:"
)

def gift_recipient_not_started_text (link :str )->str :
    return (
    f"{custom_emoji ('✋',"Paste Here")} کاربری که می‌خوای براش گیفت بخری، هنوز ربات رو استارت نکرده!\n\n"
    f"- این لینک رو براش بفرست\n"
    f"  ⌞ {link } ⌝\n"
    f"{custom_emoji ('🥇',"Paste Here")} و بعد از اینکه رو دکمه‌ی استارت زد، اینجا اعلام کن {custom_emoji ('🥇',"Paste Here")}"
    )

def gift_recipient_not_started_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("استارت کرد",callback_data ="gift_recheck_start",icon_custom_emoji_id ="Paste Here",style ='success')],
    [InlineKeyboardButton ("برگشت",callback_data ="gift_back_to_list",icon_custom_emoji_id ="Paste Here",style ='danger')],
    ])

GIFT_COMMENT_TYPE_TEXT =(
f"{custom_emoji ('💬',"Paste Here")} <b>تنظیم کامنت گیفت</b>\n\n"
"نوع کامنتی که می‌خوای همراه گیفت ارسال بشه رو انتخاب کن:\n\n"
f"{custom_emoji ('🥇',"Paste Here")} عادی (رایگان)"
)

GIFT_COMMENT_INPUT_TEXT =(
f"{custom_emoji ('🥇',"Paste Here")}{custom_emoji ('🥇',"Paste Here")} "
"متن کامنتت رو بفرست:"
)

PRODUCT_PLACEHOLDER ={
"product_gift_nft":f"{custom_emoji ('🖼',"Paste Here")} بخش گیفت NFT به‌زودی راه‌اندازی می‌شه...",
}

MAIN_PLACEHOLDER ={}

TRACK_TEXT =(
f"{custom_emoji ('⚙️',"Paste Here")} <b>پیگیری سفارش</b>\n\n"
f"{custom_emoji ('0️⃣',"Paste Here")} اگه کد پیگیری سفارشت رو داری، دکمه‌ی زیر رو بزن"
)

TRACK_ASK_CODE_TEXT =f"{custom_emoji ('🔢',"Paste Here")} کد پیگیری سفارشت رو بفرست {custom_emoji ('🔍',"Paste Here")}"

TRACK_NOT_FOUND_TEXT =(
f"{custom_emoji ('❌',"Paste Here")} کد پیگیری‌ای که فرستادی پیدا نشد.\n\nلطفاً کد پیگیری درست رو دوباره ارسال کن."
)
SUPPORT_USERNAME =_env ("SUPPORT_USERNAME")

SUPPORT_TEXT =f"{custom_emoji ('🔽',"Paste Here")} لطفاً یکی از گزینه‌های زیر رو انتخاب کن تا با پشتیبانی ارتباط بگیری"

SUPPORT_INDIRECT_TEXT =(
f"{custom_emoji ('🥇',"Paste Here")} <b>پشتیبانی آنلاین</b> {custom_emoji ('🥇',"Paste Here")}\n\n"
f"{custom_emoji ('🥇',"Paste Here")} سلام! خوش اومدی\n"
"تیم پشتیبانی ما به‌صورت آنلاین و ۲۴ ساعته آماده‌ی پاسخگویی به سوال‌هات، پیگیری سفارش‌ها و حل هر مشکلیه\n\n"
f"{custom_emoji ('🥇',"Paste Here")} پیامت رو بفرست تا در کوتاه‌ترین زمان ممکن بررسی و پاسخ داده بشه"
)

SUPPORT_SENT_CONFIRM_TEXT =(
f"{custom_emoji ('🥇',"Paste Here")} پیامت با موفقیت برای تیم پشتیبانی ارسال شد. "
f"لطفاً تا دریافت پاسخ کمی صبور باش {custom_emoji ('🥇',"Paste Here")}"
)

SUPPORT_REPLY_HEADER =f"{custom_emoji ('🥇',"Paste Here")} پاسخ پشتیبانی به پیامت:"
TRUST_CHANNEL =_env ("TRUST_CHANNEL")

TRUST_TEXT =(
f"{custom_emoji ('⭐',"Paste Here")} <b>چرا می‌تونی با خیال راحت به ما اعتماد کنی؟</b>\n\n"
"بیش از یک ساله که در زمینه‌ی خرید و فروش استارز و پرمیوم فعالیت می‌کنیم و در این مدت "
f"با صداقت، سرعت و پشتیبانی قوی، اعتماد صدها کاربر رو جلب کردیم {custom_emoji ('❤️',"Paste Here")}\n\n"
f"{custom_emoji ('✅',"Paste Here")} <b>دلایل اعتماد:</b>\n"
f"• {custom_emoji ('💳',"Paste Here")} پرداخت سریع، مطمئن و شفاف\n"
f"• {custom_emoji ('🌟',"Paste Here")} بیش از ۲۰۰ رضایت واقعی از مشتری‌ها\n"
f"• {custom_emoji ('📞',"Paste Here")} پشتیبانی فعال ۲۴ ساعته، قبل و بعد از خرید\n"
f"• {custom_emoji ('🧾',"Paste Here")} سابقه‌ی چندین ساله‌ی فعالیت، بدون هیچ گزارش منفی\n\n"
f"{custom_emoji ('📣',"Paste Here")} برای دیدن نظرات و رضایت کاربرا، می‌تونی توی کانال @{TRUST_CHANNEL } ما\n"
f"هشتگ زیر رو جست‌وجو کنی {custom_emoji ('☝️',"Paste Here")}\n\n"
f"{custom_emoji ('☝️',"Paste Here")} #رضایت_GiftIx\n"
f"اعتماد تو، افتخار ماست {custom_emoji ('💙',"Paste Here")}"
)

JOIN_TEXT =(
f"برای استفاده از ربات، لطفاً اول توی کانال‌های زیر عضو شو {custom_emoji ('🥇',"Paste Here")}\n\n"
f"{custom_emoji ('🥇',"Paste Here")} @{REPORTS_CHANNEL }\n"
f"{custom_emoji ('🥇',"Paste Here")} @{REQUIRED_CHANNEL }"
)

JOIN_CONFIRMED_TEXT =f"{custom_emoji ('✅',"Paste Here")} عضویتت تأیید شد، حالا می‌تونی از ربات استفاده کنی."

BOT_OFF_TEXT =(
f"{custom_emoji ('🔴',"Paste Here")} ربات در حال حاضر موقتاً خاموشه.\n\n"
f"به‌زودی دوباره روشن می‌شه، لطفاً کمی صبر کن {custom_emoji ('🙏',"Paste Here")}"
)

ADMIN_BROADCAST_ASK_TEXT =f"{custom_emoji ('📢',"Paste Here")} متن پیامی که می‌خوای برای تمام کاربران ربات ارسال بشه رو بفرست:"

ADMIN_VIEW_USERS_EMPTY_TEXT =f"{custom_emoji ('👥',"Paste Here")} هنوز هیچ کاربری ربات رو استارت نکرده."

ADMIN_PRICE_MENU_TEXT =f"{custom_emoji ('💰',"Paste Here")} تنظیم قیمت محصولات\n\nمحصول مورد نظر برای تغییر قیمت رو انتخاب کن:"

ADMIN_PREMIUM_PLAN_SELECT_TEXT =f"{custom_emoji ('✏️',"Paste Here")} قیمت کدوم پلن پرمیوم رو می‌خوای تغییر بدی؟"

ADMIN_GIFT_PRICE_LIST_TEXT =f"{custom_emoji ('🎀',"Paste Here")} گیفت مورد نظر برای مشاهده/تغییر قیمت رو انتخاب کن:"

def confirm_username_text (username :str )->str :
    return f"{username }\n\n{custom_emoji ('🥇',"Paste Here")} آیا نام کاربری بالا را تایید می‌کنید؟"

def premium_invoice_text (plan ,price ,username ,disc ,final )->str :
    min_discount =round (price *0.1 )
    return (
    f"<b>{custom_emoji ('🥇',"Paste Here")} صورت‌حساب خرید پرمیوم تلگرام {custom_emoji ('🥇',"Paste Here")}\n\n"
    f"{custom_emoji ('🥇',"Paste Here")}  مدت اشتراک: {plan } ماه\n"
    f"{custom_emoji ('🥇',"Paste Here")} یوزر دریافت‌کننده: </b>{username }<b>\n"
    f"{custom_emoji ('🥇',"Paste Here")} هزینه سفارش: {fmt (price )} تومان\n"
    f"{custom_emoji ('🥇',"Paste Here")} اعتبار تخفیف شما: {fmt (disc )} تومان\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} برای بهره‌مندی از تخفیف این محصول، حداقل به {fmt (min_discount )} تومان اعتبار تخفیف نیاز دارید.\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} مبلغ قابل پرداخت نهایی: {fmt (final )} تومان\n\n"
    f"{custom_emoji ('✅',"Paste Here")} اگر اطلاعات بالا را تأیید می‌کنید، روی گزینه «تأیید» کلیک کنید.</b>"
    )

def premium_success_text (plan ,username ,price ,order_id )->str :
    return (
    f"{custom_emoji ('🥇',"Paste Here")} سفارش شما با موفقیت ثبت شد!\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} پلن: {plan } ماهه\n"
    f"{custom_emoji ('🥇',"Paste Here")} یوزر: {username }\n"
    f"{custom_emoji ('🥇',"Paste Here")} مبلغ پرداخت‌شده: {fmt (price )} تومان\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} کد پیگیری سفارش : {order_id }\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} سفارش شما در حال پردازش است و به‌زودی وضعیت آن از طریق ربات اطلاع‌رسانی خواهد شد.\n\n"
    f"{custom_emoji ('🙏',"Paste Here")} از اعتماد شما سپاسگزاریم"
    )

def premium_done_text (plan ,username ,price ,order_id )->str :
    return (
    f"{custom_emoji ('🥇',"Paste Here")} سفارش شما با موفقیت انجام شد \n\n"
    f"{custom_emoji ('🥇',"Paste Here")} اطلاعات سفارش:\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} نوع خدمات: پرمیوم تلگرام\n"
    f"{custom_emoji ('🥇',"Paste Here")} پلن: {plan } ماهه\n"
    f"{custom_emoji ('🥇',"Paste Here")} یوزر: {username }\n"
    f"{custom_emoji ('🥇',"Paste Here")} مبلغ نهایی پرداخت شده:  {fmt (price )} تومان\n"
    f"{custom_emoji ('🥇',"Paste Here")} کد پیگیری سفارش: {order_id }\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} از اعتماد و انتخاب شما سپاسگزاریم."
    )

def admin_premium_text (user ,plan ,username ,price ,order_id )->str :
    uname =f"@{user .username }"if user .username else "---"
    return (
    f"{custom_emoji ('🛒',"Paste Here")} سفارش جدید - پرمیوم تلگرام\n\n"
    f"{custom_emoji ('👤',"Paste Here")} کاربر: {user .full_name } ({uname })\n"
    f"{custom_emoji ('🆔',"Paste Here")} آیدی عددی: {user .id }\n"
    f"{custom_emoji ('💫',"Paste Here")} پلن: {plan } ماهه\n"
    f"{custom_emoji ('📎',"Paste Here")} یوزر دریافت‌کننده: {username }\n"
    f"{custom_emoji ('💰',"Paste Here")} مبلغ پرداخت‌شده: {fmt (price )} تومان\n"
    f"{custom_emoji ('🔢',"Paste Here")} کد پیگیری: {order_id }"
    )

def giveaway_invoice_text (stars ,channel ,price ,disc ,final )->str :
    min_discount =round (price *0.1 )
    return (
    f"<b>{custom_emoji ('🥇',"Paste Here")} صورت‌حساب سفارش گیو‌اوی تلگرام {custom_emoji ('🥇',"Paste Here")}\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} نوع سفارش: گیو‌اوی تلگرام ({stars } استارز)\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} کانال برگزارکننده: {channel }\n"
    f"{custom_emoji ('🥇',"Paste Here")} هزینه قابل پرداخت: {fmt (price )} تومان\n"
    f"{custom_emoji ('🥇',"Paste Here")}اعتبار تخفیف شما: {fmt (disc )} تومان\n"
    f"{custom_emoji ('🥇',"Paste Here")}  برای استفاده از تخفیف این سفارش، حداقل باید {fmt (min_discount )} تومان اعتبار تخفیف داشته باشید.\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} مبلغ نهایی پرداخت: {fmt (final )} تومان\n\n"
    f"{custom_emoji ('✅',"Paste Here")} در صورت تأیید اطلاعات بالا، روی گزینه «تأیید {custom_emoji ('✔️',"Paste Here")}» کلیک کنید.</b>"
    )

def giveaway_success_text (stars ,channel ,price ,order_id )->str :
    return (
    f"{custom_emoji ('🥇',"Paste Here")} سفارش شما با موفقیت ثبت شد!\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} نوع سفارش: گیو‌اوی تلگرام ({stars } استارز)\n"
    f"{custom_emoji ('🥇',"Paste Here")} کانال: {channel }\n"
    f"{custom_emoji ('🥇',"Paste Here")} مبلغ پرداخت‌شده: {fmt (price )} تومان\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} کد پیگیری سفارش : {order_id }\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} سفارش شما در حال پردازش است و به‌زودی وضعیت آن از طریق ربات اطلاع‌رسانی خواهد شد.\n\n"
    f"{custom_emoji ('🙏',"Paste Here")} از اعتماد شما سپاسگزاریم"
    )

def giveaway_done_text (stars ,channel ,price ,order_id )->str :
    return (
    f"{custom_emoji ('🥇',"Paste Here")} سفارش شما با موفقیت انجام شد \n\n"
    f"{custom_emoji ('🥇',"Paste Here")} اطلاعات سفارش:\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} نوع خدمات: گیو‌اوی استارزی تلگرام\n"
    f"{custom_emoji ('🥇',"Paste Here")} تعداد استارز: {stars }\n"
    f"{custom_emoji ('🥇',"Paste Here")} کانال: {channel }\n"
    f"{custom_emoji ('🥇',"Paste Here")} مبلغ نهایی پرداخت شده:  {fmt (price )} تومان\n"
    f"{custom_emoji ('🥇',"Paste Here")} کد پیگیری سفارش: {order_id }\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} از اعتماد و انتخاب شما سپاسگزاریم."
    )

def admin_giveaway_text (user ,stars ,channel ,price ,order_id )->str :
    uname =f"@{user .username }"if user .username else "---"
    return (
    f"{custom_emoji ('🛒',"Paste Here")} سفارش جدید - گیو‌اوی استارزی\n\n"
    f"{custom_emoji ('👤',"Paste Here")} کاربر: {user .full_name } ({uname })\n"
    f"{custom_emoji ('🆔',"Paste Here")} آیدی عددی: {user .id }\n"
    f"{custom_emoji ('🥇',"Paste Here")} تعداد استارز: {stars }\n"
    f"{custom_emoji ('📎',"Paste Here")} کانال: {channel }\n"
    f"{custom_emoji ('💰',"Paste Here")} مبلغ پرداخت‌شده: {fmt (price )} تومان\n"
    f"{custom_emoji ('🔢',"Paste Here")} کد پیگیری: {order_id }"
    )

def ton_invoice_text (amount ,wallet ,memo ,price ,disc ,final )->str :
    return (
    f"{custom_emoji ('🥇',"Paste Here")} فاکتور خرید ارز تون\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} مقدار خرید: {amount } تون\n"
    f"{custom_emoji ('🥇',"Paste Here")} ولت آدرس دریافتی: {wallet }\n"
    f"{custom_emoji ('💬',"Paste Here")} ممو/کامنت ولت: {memo }\n"
    f"{custom_emoji ('🤑',"Paste Here")} مبلغ فاکتور:  {fmt (price )} تومان\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} حداکثر تخفیف قابل اعمال:  {fmt (min (disc ,price ))} تومان\n\n"
    f"{custom_emoji ('💳',"Paste Here")} مبلغ نهایی:  {fmt (final )} تومان\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} در صورتی که جزئیات بالا مورد تأیید شماست \n"
    f"روی دکمه «تأیید {custom_emoji ('✅',"Paste Here")}» کلیک کنید."
    )

def ton_success_text (amount ,wallet ,price ,order_id )->str :
    return (
    f"{custom_emoji ('🥇',"Paste Here")} سفارش شما با موفقیت ثبت شد.\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} نوع خدمات : خرید ارز تون\n"
    f"{custom_emoji ('🥇',"Paste Here")} تعداد : {amount }\n"
    f"{custom_emoji ('🥇',"Paste Here")} آدرس ولت : {wallet }\n"
    f"{custom_emoji ('🤑',"Paste Here")} مبلغ پرداختی :  {fmt (price )} تومان\n"
    f"{custom_emoji ('🥇',"Paste Here")} کد پیگیری سفارش : {order_id }\n\n"
    f"{custom_emoji ('⏳',"Paste Here")} سفارش شما در حال پردازش است و به‌زودی وضعیت آن از طریق ربات اطلاع‌رسانی خواهد شد\n\n"
    f"{custom_emoji ('🙏',"Paste Here")}"
    )

def ton_done_text (amount ,wallet ,price ,order_id )->str :
    return (
    f"{custom_emoji ('🥇',"Paste Here")}سفارش شما با موفقیت انجام شد {custom_emoji ('🥇',"Paste Here")}\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} اطلاعات سفارش:\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} نوع خدمات: خرید ارز تون\n"
    f"{custom_emoji ('🥇',"Paste Here")} تعداد: {amount } TON\n"
    f"{custom_emoji ('🥇',"Paste Here")} ولت تون: {wallet }\n"
    f"{custom_emoji ('🥇',"Paste Here")} مبلغ نهایی پرداخت شده:  {fmt (price )} تومان\n"
    f"{custom_emoji ('🥇',"Paste Here")} کد پیگیری سفارش: {order_id }\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} از اعتماد و انتخاب شما سپاسگزاریم"
    )

def tonbal_invoice_text (amount ,username ,price ,disc ,final )->str :
    min_discount =round (price *0.1 )
    return (
    f"<b>{custom_emoji ('🥇',"Paste Here")} فاکتور شارژ تون بالانس {custom_emoji ('🥇',"Paste Here")}\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} مقدار شارژ: {amount } TON\n"
    f"{custom_emoji ('🥇',"Paste Here")} یوزر دریافت‌کننده: </b>{username }<b>\n"
    f"{custom_emoji ('🥇',"Paste Here")} مبلغ فاکتور: {fmt (price )} تومان\n"
    f"{custom_emoji ('🥇',"Paste Here")} اعتبار تخفیف شما: {fmt (disc )} تومان\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} برای بهره‌مندی از تخفیف این محصول، حداقل به {fmt (min_discount )} تومان اعتبار تخفیف نیاز دارید.\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} مبلغ قابل پرداخت نهایی: {fmt (final )} تومان\n\n"
    f"{custom_emoji ('✅',"Paste Here")} اگر اطلاعات بالا را تأیید می‌کنید، روی گزینه «تأیید» کلیک کنید.</b>"
    )

def tonbal_success_text (amount ,username ,price ,order_id )->str :
    return (
    f"{custom_emoji ('🥇',"Paste Here")} سفارش شما با موفقیت ثبت شد!\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} نوع خدمات: شارژ تون بالانس\n"
    f"{custom_emoji ('🥇',"Paste Here")} یوزر: {username }\n"
    f"{custom_emoji ('🥇',"Paste Here")} مبلغ پرداخت‌شده: {fmt (price )} تومان\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} کد پیگیری سفارش : {order_id }\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} سفارش شما در حال پردازش است و به‌زودی وضعیت آن از طریق ربات اطلاع‌رسانی خواهد شد.\n\n"
    f"{custom_emoji ('🙏',"Paste Here")} از اعتماد شما سپاسگزاریم"
    )

def tonbal_done_text (amount ,username ,price ,order_id )->str :
    return (
    f"{custom_emoji ('🥇',"Paste Here")} سفارش شما با موفقیت انجام شد \n\n"
    f"{custom_emoji ('🥇',"Paste Here")} اطلاعات سفارش:\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} نوع خدمات: شارژ تون بالانس\n"
    f"{custom_emoji ('🥇',"Paste Here")} یوزر: {username }\n"
    f"{custom_emoji ('🥇',"Paste Here")} مبلغ نهایی پرداخت شده:  {fmt (price )} تومان\n"
    f"{custom_emoji ('🥇',"Paste Here")} کد پیگیری سفارش: {order_id }\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} از اعتماد و انتخاب شما سپاسگزاریم."
    )

def admin_tonbal_text (user ,amount ,username ,price ,order_id ,tx_hash :str ="-")->str :
    uname =f"@{user .username }"if user .username else "---"
    return (
    f"{custom_emoji ('🛒',"Paste Here")} سفارش جدید - شارژ تون بالانس\n\n"
    f"{custom_emoji ('👤',"Paste Here")} کاربر: {user .full_name } ({uname })\n"
    f"{custom_emoji ('🆔',"Paste Here")} آیدی عددی: {user .id }\n"
    f"{custom_emoji ('💫',"Paste Here")} مقدار شارژ: {amount } TON\n"
    f"{custom_emoji ('📎',"Paste Here")} یوزر دریافت‌کننده: {username }\n"
    f"{custom_emoji ('💰',"Paste Here")} مبلغ پرداخت‌شده: {fmt (price )} تومان\n"
    f"{custom_emoji ('🔢',"Paste Here")} کد پیگیری: {order_id }\n"
    f"{custom_emoji ('🥇',"Paste Here")} Hash: {tx_hash }"
    )

def stars_invoice_text (count ,username ,price ,disc ,final )->str :
    min_discount =round (price *0.1 )
    return (
    f"{custom_emoji ('🥇',"Paste Here")} <b>جزئیات سفارش استارز</b> {custom_emoji ('🥇',"Paste Here")}\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} <b>تعداد انتخابی:</b> {count }\n"
    f"{custom_emoji ('🥇',"Paste Here")} <b>آیدی دریافت‌کننده:</b> {username }\n"
    f"{custom_emoji ('🥇',"Paste Here")} <b>مبلغ قابل پرداخت:</b> {fmt (price )} تومان\n"
    f"{custom_emoji ('🥇',"Paste Here")} <b>موجودی تخفیف شما:</b> {fmt (disc )} تومان\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} <b>برای استفاده از تخفیف این سفارش، حداقل باید {fmt (min_discount )} تومان اعتبار تخفیف داشته باشید.</b>\n\n"
    f"مبلغ نهایی قابل پرداخت: {fmt (final )} تومان\n\n"
    "در صورت تأیید اطلاعات بالا، روی گزینه «تأیید» کلیک کنید."
    )

def stars_success_text (count ,username ,price ,order_id )->str :
    return (
    f"{custom_emoji ('✅',"Paste Here")} <b>سفارش شما با موفقیت ثبت شد!</b>\n\n"
    f"{custom_emoji ('😀',"Paste Here")} نوع خدمات: خرید استارز تلگرام\n"
    f"{custom_emoji ('🕺',"Paste Here")} تعداد: {count } استارز\n"
    f"{custom_emoji ('😎',"Paste Here")} نام کاربری دریافت‌کننده: {username }\n"
    f"{custom_emoji ('🤑',"Paste Here")} مبلغ پرداختی:  {fmt (price )} تومان\n"
    f"{custom_emoji ('🔑',"Paste Here")} کد پیگیری سفارش : {order_id }\n\n"
    f"{custom_emoji ('⏳',"Paste Here")} سفارش شما در حال پردازش است و به‌زودی وضعیت آن از طریق ربات اطلاع‌رسانی خواهد شد\n\n"
    f"{custom_emoji ('🙏',"Paste Here")} با تشکر"
    )
def stars_done_text (count ,username ,price ,order_id )->str :
    return (
    f"{custom_emoji ('✅',"Paste Here")} <b>سفارش شما با موفقیت انجام شد 🎉</b>\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} اطلاعات سفارش:\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} نوع خدمات: خرید استارز تلگرام\n"
    f"{custom_emoji ('🥇',"Paste Here")} تعداد: {count } استارز\n"
    f"{custom_emoji ('📎',"Paste Here")} یوزر دریافت‌کننده: {username }\n"
    f"{custom_emoji ('🥇',"Paste Here")} مبلغ نهایی پرداخت شده:  {fmt (price )} تومان\n"
    f"کد پیگیری سفارش: {order_id }\n\n"
    f"{custom_emoji ('🙂',"Paste Here")} از اعتماد و انتخاب شما سپاسگزاریم"
    )

def admin_stars_text (user ,count ,username ,price ,order_id )->str :
    uname =f"@{user .username }"if user .username else "---"
    return (
    f"{custom_emoji ('🛒',"Paste Here")} سفارش جدید - استارز تلگرام\n\n"
    f"{custom_emoji ('👤',"Paste Here")} کاربر: {user .full_name } ({uname })\n"
    f"{custom_emoji ('🆔',"Paste Here")} آیدی عددی: {user .id }\n"
    f"{custom_emoji ('⭐️',"Paste Here")} تعداد استارز: {count }\n"
    f"{custom_emoji ('📎',"Paste Here")} یوزر دریافت‌کننده: {username }\n"
    f"{custom_emoji ('💰',"Paste Here")} مبلغ پرداخت‌شده: {fmt (price )} تومان\n"
    f"{custom_emoji ('🔢',"Paste Here")} کد پیگیری: {order_id }"
    )

def gift_label (key :str )->str :
    g =GIFTS [key ]
    return f"گیفت {g ['name']} ({g ['stars']} {custom_emoji ('⭐️',"Paste Here")})"

GIFT_CUSTOM_EMOJI_IDS ={}
def gift_value_display (key :str )->str :
    g =GIFTS [key ]
    emoji_id =GIFT_CUSTOM_EMOJI_IDS .get (key )
    emoji_part =custom_emoji (g ["emoji"],emoji_id )if emoji_id else g ["emoji"]
    return f"{emoji_part } {g ['name']} ({g ['stars']})"

def gift_invoice_text (key ,username ,hidden ,comment ,price ,disc ,final )->str :
    hide_str ="مخفی (Hidden)"if hidden else "نمایان (Visible)"
    min_discount =round (price *0.1 )
    comment_line =f"\n{custom_emoji ('💬',"Paste Here")} کامنت: {comment }"if comment else ""
    body =(
    f"{custom_emoji ('🥇',"Paste Here")} صورت‌حساب خرید گیفت تلگرام\n"
    f"{custom_emoji ('🥇',"Paste Here")} نوع گیفت: {gift_value_display (key )}\n"
    f"{custom_emoji ('🥇',"Paste Here")} یوزر دریافت‌کننده: {username }\n"
    f"{custom_emoji ('🥇',"Paste Here")} وضعیت نمایش گیفت: {hide_str } {comment_line }\n"
    f"{custom_emoji ('🥇',"Paste Here")} هزینه قابل پرداخت: {fmt (price )} تومان\n"
    f"{custom_emoji ('🥇',"Paste Here")} اعتبار تخفیف: {fmt (disc )} تومان\n"
    f"{custom_emoji ('🥇',"Paste Here")} برای استفاده از تخفیف این سفارش، حداقل باید {fmt (min_discount )} تومان اعتبار تخفیف داشته باشید.\n\n"
    f"مبلغ نهایی پرداخت: {fmt (final )} تومان\n\n"
    f"{custom_emoji ('✅',"Paste Here")} اگر اطلاعات بالا مورد تأیید شماست، روی گزینه «تأیید» کلیک کنید."
    )
    return f"<b>{body }</b>"

def gift_success_text (key ,username ,price ,order_id )->str :
    return (
    f"{custom_emoji ('🥇',"Paste Here")} سفارش شما با موفقیت ثبت شد!\n\n"
    f"{custom_emoji ('🥇',"Paste Here")}  نوع خدمات: خرید گیفت استارز\n"
    f"{custom_emoji ('🥇',"Paste Here")} گیفت: {gift_label (key )}\n"
    f"{custom_emoji ('🥇',"Paste Here")} یوزر دریافت‌کننده: {username }\n"
    f"{custom_emoji ('🤑',"Paste Here")} مبلغ پرداختی:  {fmt (price )} تومان\n"
    f"{custom_emoji ('🔑',"Paste Here")} کد پیگیری سفارش : {order_id }\n\n"
    f"{custom_emoji ('⏳',"Paste Here")} سفارش شما در حال پردازش است و به‌زودی وضعیت آن از طریق ربات اطلاع‌رسانی خواهد شد.\n\n"
    f"{custom_emoji ('🙏',"Paste Here")} از اعتماد شما سپاسگزاریم."
    )

def gift_done_text (key ,username ,price ,order_id )->str :
    return (
    f"{custom_emoji ('🥇',"Paste Here")} سفارش شما با موفقیت انجام شد {custom_emoji ('🥇',"Paste Here")}\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} اطلاعات سفارش:\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} نوع خدمات: خرید گیفت استارز\n"
    f"{custom_emoji ('🥇',"Paste Here")} گیفت: {gift_label (key )}\n"
    f"{custom_emoji ('📎',"Paste Here")} یوزر دریافت‌کننده: {username }\n"
    f"{custom_emoji ('💳',"Paste Here")} مبلغ نهایی پرداخت شده:  {fmt (price )} تومان\n"
    f"{custom_emoji ('🔒',"Paste Here")} کد پیگیری سفارش: {order_id }\n\n"
    f"{custom_emoji ('🙂',"Paste Here")} از اعتماد و انتخاب شما سپاسگزاریم"
    )

def admin_gift_text (user ,key ,username ,hidden ,comment ,price ,order_id )->str :
    uname =f"@{user .username }"if user .username else "---"
    hide_str =f"{custom_emoji ('✅',"Paste Here")} بله"if hidden else f"{custom_emoji ('❌',"Paste Here")} خیر"
    comment_display =f"<code>{comment }</code>"if comment else "ندارد"
    return (
    f"{custom_emoji ('🛒',"Paste Here")} سفارش جدید - گیفت استارز\n\n"
    f"{custom_emoji ('👤',"Paste Here")} کاربر: {user .full_name } ({uname })\n"
    f"{custom_emoji ('🆔',"Paste Here")} آیدی عددی: {user .id }\n"
    f"{custom_emoji ('🎁',"Paste Here")} گیفت: {gift_label (key )}\n"
    f"{custom_emoji ('📎',"Paste Here")} یوزر دریافت‌کننده: {username }\n"
    f"{custom_emoji ('🔒',"Paste Here")} هاید: {hide_str }\n"
    f"{custom_emoji ('💬',"Paste Here")} کامنت: {comment_display }\n"
    f"{custom_emoji ('💰',"Paste Here")} مبلغ پرداخت‌شده: {fmt (price )} تومان\n"
    f"{custom_emoji ('🔢',"Paste Here")} کد پیگیری: {order_id }"
    )

def admin_support_text (user ,message_text :str )->str :
    uname =f"@{user .username }"if user .username else "---"
    return (
    f"{custom_emoji ('📨',"Paste Here")} پیام جدید پشتیبانی\n\n"
    f"{custom_emoji ('👤',"Paste Here")} کاربر: {user .full_name } ({uname })\n"
    f"{custom_emoji ('🆔',"Paste Here")} آیدی عددی: {user .id }\n\n"
    f"{custom_emoji ('💬',"Paste Here")} متن پیام:\n{message_text }"
    )

def order_report_fields (order :dict ):
    if order ["type"]=="premium":
        return "پرمیوم تلگرام",f"{custom_emoji ('💎',"Paste Here")}",f"{order ['plan']} ماهه"
    if order ["type"]=="ton":
        return "خرید ارز تون",f"{custom_emoji ('💱',"Paste Here")}",f"{order ['amount']} TON"
    if order ["type"]=="stars":
        return "استارز تلگرام",f"{custom_emoji ('⭐️',"Paste Here")}",f"{order ['count']} {custom_emoji ('🌟',"Paste Here")}"
    if order ["type"]=="referral_reward":
        return "جایزه رفرال",f"{custom_emoji ('🎁',"Paste Here")}",gift_label (order ["key"])
    if order ["type"]=="giveaway":
        return "گیو‌اوی استارزی",f"{custom_emoji ('🥇',"Paste Here")}",f"{order ['stars']} استارز"
    if order ["type"]=="tonbal":
        return "شارژ تون بالانس",f"{custom_emoji ('🥇',"Paste Here")}",f"{order ['amount']} TON"

    return "گیفت استارز",f"{custom_emoji ('🎁',"Paste Here")}",gift_label (order ["key"])

def price_display (order :dict )->str :
    if order .get ("price",0 )<=0 :
        return f"رایگان {custom_emoji ('🎁',"Paste Here")}"
    return f"{fmt (order ['price'])} تومان"

def mask_user_id (uid )->str :
    s =str (uid )
    if len (s )<=4 :
        return s
    return f"{s [:2 ]}{'*'*(len (s )-4 )}{s [-2 :]}"

def report_text (buyer_name :str ,order :dict )->str :
    label ,emoji ,qty =order_report_fields (order )
    return (
    f"{custom_emoji ('🛍',"Paste Here")} گزارش #خرید_موفق {custom_emoji ('✅',"Paste Here")}\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} خریدار: {mask_user_id (order .get ('user_id',''))}\n"
    f"{custom_emoji ('🥇',"Paste Here")} سفارش : {label } {emoji }\n"
    f"{custom_emoji ('🥇',"Paste Here")} تعداد: {qty }\n"
    f"{custom_emoji ('💳',"Paste Here")} مبلغ پرداخت شده :  {price_display (order )} \n\n"
    f"{custom_emoji ('⏳',"Paste Here")} {persian_now_str ()} \n"
    f"{custom_emoji ('🥇',"Paste Here")} @{BOT_USERNAME }"
    )


async def send_report_to_channel (context :ContextTypes .DEFAULT_TYPE ,order :dict )->None :
    try :
        buyer_name =order .get ("buyer_name")or "کاربر"
        await context .bot .send_message (
        f"@{REPORTS_CHANNEL }",
        report_text (buyer_name ,order ),
        reply_markup =report_kb (),
        parse_mode ="HTML",
        )
    except Exception :
        logging .exception ("خطا در ارسال گزارش به کانال (احتمالا ربات ادمین کانال نیست)")

def order_status_text (order :dict )->str :
    type_ =order ["type"]
    status_label =f"تکمیل شده {custom_emoji ('✅',"Paste Here")}"if order .get ("status")=="done"else f"در حال انجام {custom_emoji ('⏳',"Paste Here")}"

    if type_ =="premium":
        label ,emoji ="پرمیوم تلگرام",f"{custom_emoji ('💎',"Paste Here")}"
        qty =f"{order ['plan']} ماهه"
        extra =f"{custom_emoji ('📎',"Paste Here")} یوزر دریافت‌کننده: {order ['username']}"
    elif type_ =="ton":
        label ,emoji ="خرید ارز تون",f"{custom_emoji ('⚡️',"Paste Here")}"
        qty =f"{order ['amount']} تون"
        extra =f"{custom_emoji ('🔓',"Paste Here")} آدرس ولت کاربر دریافت کننده: {order ['wallet']}"
    elif type_ =="stars":
        label ,emoji ="استارز تلگرام",f"{custom_emoji ('⭐️',"Paste Here")}"
        qty =f"{order ['count']} عدد"
        extra =f"{custom_emoji ('📎',"Paste Here")} یوزر دریافت‌کننده: {order ['username']}"
    elif type_ =="referral_reward":
        label ,emoji ="جایزه رفرال",f"{custom_emoji ('🎁',"Paste Here")}"
        qty =gift_label (order ["key"])
        extra =f"{custom_emoji ('📎',"Paste Here")} یوزر دریافت‌کننده: {order ['username']}"
    elif type_ =="giveaway":
        label ,emoji ="گیو‌اوی استارزی",f"{custom_emoji ('🥇',"Paste Here")}"
        qty =f"{order ['stars']} استارز"
        extra =f"{custom_emoji ('📎',"Paste Here")} کانال: {order ['channel']}"
    elif type_ =="tonbal":
        label ,emoji ="شارژ تون بالانس",f"{custom_emoji ('🥇',"Paste Here")}"
        qty =f"{order ['amount']} TON"
        extra =f"{custom_emoji ('📎',"Paste Here")} یوزر دریافت‌کننده: {order ['username']}"
    else :
        label ,emoji ="گیفت استارز",f"{custom_emoji ('🎁',"Paste Here")}"
        qty =gift_label (order ["key"])
        extra =f"{custom_emoji ('📎',"Paste Here")} یوزر دریافت‌کننده: {order ['username']}"

    date_raw =order .get ("created_at",persian_now_str ())
    parts =date_raw .split ()
    date_display =f"{parts [0 ]} ساعت {parts [-1 ]}"if len (parts )>=2 else date_raw

    return (
    f"{custom_emoji ('🔢',"Paste Here")} مشخصات سفارش \n\n"
    f"{custom_emoji ('📦',"Paste Here")} نوع سفارش: {label } {emoji }\n"
    f"{custom_emoji ('📊',"Paste Here")} تعداد: {qty }\n"
    f"{custom_emoji ('💼',"Paste Here")} قیمت:  {price_display (order )}\n"
    f"{custom_emoji ('📱',"Paste Here")} وضعیت: {status_label }\n\n\n"
    f"{extra }\n"
    f"{custom_emoji ('🗓️',"Paste Here")} تاریخ و ساعت: {date_display }"
    )

def admin_panel_text ()->str :
    status =f"{custom_emoji ('🟢',"Paste Here")} روشن"if BOT_ENABLED else f"{custom_emoji ('🔴',"Paste Here")} خاموش"
    ref_status =f"{custom_emoji ('🟢',"Paste Here")} فعال"if REFERRAL_POINTS_ENABLED else f"{custom_emoji ('🔴',"Paste Here")} غیرفعال"
    return (
    f"{custom_emoji ('🛠',"Paste Here")} <b>پنل مدیریت ربات</b>\n\n"
    f"{custom_emoji ('🔌',"Paste Here")} وضعیت ربات: {status }\n"
    f"{custom_emoji ('🎁',"Paste Here")} جایزه دعوت: {ref_status }\n"
    f"{custom_emoji ('🥇',"Paste Here")} درصد پورسانت افیلیت: <b>{fmt (AFFILIATE_COMMISSION_PERCENT )}٪</b>\n\n"
    f"{custom_emoji ('ℹ️',"Paste Here")} یکی از دسته‌های زیر رو انتخاب کن:"
    )

def admin_ask_discount_code_text ()->str :
    return f"{custom_emoji ('🎟',"Paste Here")} کد تخفیف را بفرست:"


def admin_ask_discount_percent_text ()->str :
    return f"{custom_emoji ('🥇',"Paste Here")} درصد تخفیف را بگو:"


def admin_ask_discount_time_text ()->str :
    return f"{custom_emoji ('⏳',"Paste Here")} تایم اعتبار را به ساعت بفرست (مثلاً 24):"


def admin_ask_discount_limit_text ()->str :
    return f"{custom_emoji ('🔢',"Paste Here")} لیمیت استفاده را بفرست:"


def admin_discount_products_prompt_text (selected :list [str ]|None =None )->str :
    selected =[p for p in (selected or [])if p in DISCOUNT_PRODUCT_ORDER ]
    current =discount_products_label_text (selected )
    return (
    f"{custom_emoji ('🧩',"Paste Here")} حالا مشخص کن این کد برای کدام محصولات فعال باشد\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} انتخاب فعلی: {current }\n\n"
    f"{custom_emoji ('🌐',"Paste Here")} اگر هیچ محصولی انتخاب نکنی، کد برای همه محصولات معتبر خواهد بود."
    )


def admin_discount_created_text (display_code :str ,percent ,hours ,limit ,products =None )->str :
    products_text =discount_products_label_text (products )
    return (
    f"{custom_emoji ('💋',"Paste Here")} کد تخفیف ساخته شد\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} کد: {display_code }\n"
    f"{custom_emoji ('🥇',"Paste Here")} درصد تخفیف: {percent }%\n"
    f"{custom_emoji ('⏳',"Paste Here")} اعتبار: {hours } ساعت\n"
    f"{custom_emoji ('🔢',"Paste Here")} لیمیت: {limit }\n"
    f"{custom_emoji ('🧩',"Paste Here")} محصولات مجاز: {products_text }"
    )

def admin_ask_giftcode_code_text ()->str :
    return "کدتو بگو:"

def admin_ask_giftcode_gift_text ()->str :
    return "حالا گیفتی که با این کد رایگان داده میشه رو انتخاب کن:"

def admin_ask_giftcode_limit_text ()->str :
    return "لیمیت استفاده شو بگو: (یعنی این کد در کل چند بار قابل استفاده باشه)"

def admin_giftcode_created_text (display_code :str ,gift_key :str ,limit :int )->str :
    return (
    f"{custom_emoji ('🎁',"Paste Here")} کد جایزه مفتکی ساخته شد\n\n"
    f"• کد: {display_code }\n"
    f"• گیفت: {gift_label (gift_key )}\n"
    f"• لیمیتش: {limit }\n\n"
    f"هر کسی این کد رو به ربات بفرسته، یه {GIFTS [gift_key ]['name']} رایگان می‌گیره (هر اکانت فقط یک‌بار از این کد می‌تونه استفاده کنه، و در کل فقط {limit } بار قابل استفاده‌ست)."
    )

def giftcode_already_used_text ()->str :
    return (
    f"ای ادم زرنگ {custom_emoji ('🤠',"Paste Here")}\n\n"
    f"فقط یه بار میتونی از کد جایزه استفاده کنی {custom_emoji ('🫰',"Paste Here")}"
    )

def giftcode_limit_reached_text ()->str :
    return (
    "با عرض پوزش...\n"
    f"دیر اومدی تموم شد ایشالا دفعه بعدی{custom_emoji ('🥇',"Paste Here")}"
    )

def giftcode_success_text (gift_key :str )->str :
    return f"اینم {GIFTS [gift_key ]['name']} رایگانت {custom_emoji ('🧸',"Paste Here")}"

def discount_found_text (percent )->str :
    return (
    f"کد تخفیف پیدا شددد {custom_emoji ('🥇',"Paste Here")}\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} درصد تخفیف: {percent }%\n\n"
    f"توی خرید بعدیت اعمال میشه {custom_emoji ('🥇',"Paste Here")}"
    )

def discount_expired_text ()->str :
    return f"تایم کد تخفیفت تموم شده {custom_emoji ('🥇',"Paste Here")}{custom_emoji ('🥇',"Paste Here")}"


DISCOUNT_PRODUCT_LABELS ={
"premium":f"{custom_emoji ('💎',"Paste Here")} پرمیوم",
"stars":f"{custom_emoji ('⭐',"Paste Here")} استارز",
"gift":f"{custom_emoji ('🎁',"Paste Here")} گیفت استارز",
"ton":f"{custom_emoji ('💱',"Paste Here")} تون",
"giveaway":f"{custom_emoji ('🎉',"Paste Here")} گیو‌اوی",
"tonbal":f"{custom_emoji ('🥇',"Paste Here")} شارژ تون بالانس",
}

DISCOUNT_PRODUCT_ORDER =["premium","stars","gift","ton","giveaway","tonbal"]


def discount_product_label (product_key :str )->str :
    return DISCOUNT_PRODUCT_LABELS .get (product_key ,product_key )


def discount_products_label_text (products :list [str ]|tuple [str ,...]|set [str ]|None )->str :
    normalized =[p for p in (products or [])if p in DISCOUNT_PRODUCT_ORDER ]
    if not normalized :
        return f"{custom_emoji ('🌐',"Paste Here")} همه محصولات"
    return "، ".join (discount_product_label (p )for p in normalized )


def discount_code_applies_to_product (entry :dict ,product_key :str )->bool :
    allowed =[p for p in entry .get ("products",[])if p in DISCOUNT_PRODUCT_ORDER ]
    return not allowed or product_key in allowed


def set_active_pending_invoice (context :ContextTypes .DEFAULT_TYPE ,product_key :str )->None :
    context .user_data ["active_pending_invoice_key"]=product_key


def clear_active_pending_invoice (context :ContextTypes .DEFAULT_TYPE )->None :
    context .user_data .pop ("active_pending_invoice_key",None )


def get_pending_invoice_payload (context :ContextTypes .DEFAULT_TYPE ):
    mapping =[
    ("pending_premium","premium"),
    ("pending_stars","stars"),
    ("pending_gift","gift"),
    ("pending_giveaway","giveaway"),
    ("pending_ton","ton"),
    ("pending_tonbal","tonbal"),
    ]
    key_to_storage ={product_key :storage_key for storage_key ,product_key in mapping }

    active_product_key =context .user_data .get ("active_pending_invoice_key")
    if active_product_key in key_to_storage :
        storage_key =key_to_storage [active_product_key ]
        payload =context .user_data .get (storage_key )
        if payload :
            return storage_key ,active_product_key ,payload

    for storage_key ,product_key in mapping :
        payload =context .user_data .get (storage_key )
        if payload :
            return storage_key ,product_key ,payload
    return None ,None ,None


def render_invoice_for_payload (product_key :str ,payload :dict ,user_id :int ):
    disc =get_user (user_id )["discount_balance"]
    if product_key =="premium":
        price =payload .get ("price",0 )
        final =compute_final_price (payload ,user_id )
        return premium_invoice_text (payload .get ("plan","?"),price ,payload .get ("username","-"),disc ,final ),invoice_kb (payload .get ("discount_applied",False ))
    if product_key =="stars":
        price =payload .get ("price",0 )
        final =compute_final_price (payload ,user_id )
        return stars_invoice_text (payload .get ("count",0 ),payload .get ("username","-"),price ,disc ,final ),stars_invoice_kb (payload .get ("discount_applied",False ))
    if product_key =="gift":
        price =payload .get ("price",0 )
        final =compute_final_price (payload ,user_id )
        return gift_invoice_text (payload .get ("key",""),payload .get ("username","-"),payload .get ("hidden",False ),payload .get ("comment"),price ,disc ,final ),gift_invoice_kb (payload .get ("hidden",False ),bool (payload .get ("comment")),payload .get ("discount_applied",False ))
    if product_key =="ton":
        price =payload .get ("price",0 )
        final =compute_final_price (payload ,user_id )
        return ton_invoice_text (payload .get ("amount",0 ),payload .get ("wallet","-"),payload .get ("memo","ندارد"),price ,disc ,final ),ton_invoice_kb (payload .get ("discount_applied",False ))
    if product_key =="giveaway":
        price =payload .get ("price",0 )
        final =compute_final_price (payload ,user_id )
        return giveaway_invoice_text (payload .get ("stars",0 ),payload .get ("channel","-"),price ,disc ,final ),giveaway_invoice_kb ()
    if product_key =="tonbal":
        price =payload .get ("price",0 )
        final =compute_final_price (payload ,user_id )
        return tonbal_invoice_text (payload .get ("amount",0 ),payload .get ("username","-"),price ,disc ,final ),tonbal_invoice_kb (payload .get ("discount_applied",False ))
    return None ,None


async def edit_current_invoice_message (context :ContextTypes .DEFAULT_TYPE ,user_id :int )->bool :
    message_ref =context .user_data .get ("pending_invoice_ref")or {}
    chat_id =message_ref .get ("chat_id")
    message_id =message_ref .get ("message_id")
    if not chat_id or not message_id :
        return False
    _ ,product_key ,payload =get_pending_invoice_payload (context )
    if not payload :
        return False
    text ,markup =render_invoice_for_payload (product_key ,payload ,user_id )
    if text is None :
        return False
    await context .bot .edit_message_text (
    chat_id =chat_id ,
    message_id =message_id ,
    text =text ,
    reply_markup =markup ,
    parse_mode ="HTML",
    )
    return True


async def apply_discount_code_to_current_invoice (update :Update ,context :ContextTypes .DEFAULT_TYPE ,user ,code_text :str )->bool :
    _ ,product_key ,payload =get_pending_invoice_payload (context )
    if not payload :
        return False

    code =code_text .strip ().upper ()
    if not code or " "in code :
        await update .message .reply_text (
        f"{custom_emoji ('⚠️',"Paste Here")} کد نامعتبره. بدون فاصله دوباره بفرست.",
        reply_markup =discount_code_back_kb (),
        parse_mode ="HTML",
        do_quote =True ,
        )
        return True

    entry =DISCOUNT_CODES .get (code )
    if not entry :
        await update .message .reply_text (
        f"{custom_emoji ('❌',"Paste Here")} این کد تخفیف پیدا نشد.",
        reply_markup =discount_code_back_kb (),
        parse_mode ="HTML",
        do_quote =True ,
        )
        return True

    if is_discount_expired (entry )or entry .get ("used_count",0 )>=entry .get ("limit",0 ):
        await update .message .reply_text (discount_expired_text (),reply_markup =discount_code_back_kb (),parse_mode ="HTML",do_quote =True )
        return True

    if not discount_code_applies_to_product (entry ,product_key ):
        allowed =discount_products_label_text (entry .get ("products",[]))
        await update .message .reply_text (
        f"{custom_emoji ('🚫',"Paste Here")} این کد فقط برای {allowed } معتبره و روی این سفارش قابل استفاده نیست.",
        reply_markup =discount_code_back_kb (),
        parse_mode ="HTML",
        do_quote =True ,
        )
        return True

    base_price =payload .get ("base_price",payload .get ("price",0 ))
    percent =float (entry .get ("percent",0 )or 0 )
    new_price =max (round (base_price *(1 -percent /100 )),0 )
    payload ["base_price"]=base_price
    payload ["price"]=new_price
    payload ["discount_code"]=code
    payload ["discount_percent"]=percent
    payload ["discount_amount"]=max (base_price -new_price ,0 )
    entry ["used_count"]=entry .get ("used_count",0 )+1
    payload ["discount_code_applied_at"]=time .time ()
    save_data ()

    applied_text =(
    f"{custom_emoji ('🎟',"Paste Here")} کد تخفیف با موفقیت اعمال شد\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} کد: {code }\n"
    f"{custom_emoji ('🥇',"Paste Here")} درصد تخفیف: {percent }%\n"
    f"{custom_emoji ('💰',"Paste Here")} کاهش قیمت: {fmt (max (base_price -new_price ,0 ))} تومان\n"
    f"{custom_emoji ('✅',"Paste Here")} مبلغ جدید همین الان روی فاکتور ثبت شد."
    )
    await update .message .reply_text (applied_text ,parse_mode ="HTML",do_quote =True )
    await edit_current_invoice_message (context ,user .id )
    return True

def admin_ask_deactivate_code_text ()->str :
    return "کدی که میخوای غیرفعالش کنی رو بگو:"

def admin_code_deactivated_text (code :str )->str :
    return f"{custom_emoji ('❌',"Paste Here")} کد «{code }» غیرفعال شد و دیگه قابل استفاده نیست."

def admin_code_not_found_text ()->str :
    return "همچین کدی (نه توی کدهای تخفیف نه توی کدهای جایزه مفتکی) پیدا نشد."

def broadcast_confirm_text (text :str )->str :
    return (
    f"{custom_emoji ('📢',"Paste Here")} متن زیر برای تمام کاربران ربات ارسال خواهد شد:\n\n"
    f"{text }\n\n"
    "آیا مطمئن هستید؟"
    )

def broadcast_message_text (text :str )->str :
    return f"{custom_emoji ('👤',"Paste Here")} پیام مدیریت به تمام کاربران\n\n{text }"

def broadcast_done_text (success :int ,fail :int )->str :
    return f"{custom_emoji ('✅',"Paste Here")} پیام به {success } کاربر ارسال شد.\n{custom_emoji ('❌',"Paste Here")} ارسال به {fail } کاربر ناموفق بود."

def view_users_text ()->str :
    if not USERS :
        return ADMIN_VIEW_USERS_EMPTY_TEXT
    lines =[]
    for uid ,udata in USERS .items ():
        name =USER_NAMES .get (uid ,"ناشناس")
        lines .append (f"{custom_emoji ('👤',"Paste Here")} {name } | {custom_emoji ('🆔',"Paste Here")} {uid } | {custom_emoji ('💰',"Paste Here")} {fmt (udata ['balance'])} تومان")
    header =f"{custom_emoji ('👥',"Paste Here")} کاربران ربات ({len (USERS )} نفر)\n\n"
    body ="\n".join (lines )
    full =header +body
    if len (full )>4000 :
        full =full [:4000 ]+"\n\n...و بقیه (متن بریده شد)"
    return full

def admin_stats_text ()->str :
    total_users =len (USERS )
    total_orders =len (ORDER_LOG )

    now_tehran =datetime .now (TEHRAN_TZ )
    today_start_ts =now_tehran .replace (hour =0 ,minute =0 ,second =0 ,microsecond =0 ).timestamp ()

    done_orders =[e for e in ORDER_LOG if e .get ("status")=="done"]
    today_done_orders =[e for e in done_orders if e .get ("ts",0 )>=today_start_ts ]

    total_revenue =sum (e .get ("price",0 )for e in done_orders )
    total_profit =sum (e .get ("profit",0 )for e in done_orders )
    today_revenue =sum (e .get ("price",0 )for e in today_done_orders )
    today_profit =sum (e .get ("profit",0 )for e in today_done_orders )

    return (
    f"{custom_emoji ('🥇',"Paste Here")} <b>آمار ربات</b> {custom_emoji ('🥇',"Paste Here")}\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} تعداد کل کاربران: <b>{fmt (total_users )}</b> نفر\n"
    f"{custom_emoji ('🥇',"Paste Here")} تعداد کل سفارش‌ها: <b>{fmt (total_orders )}</b>\n\n"
    f"{custom_emoji ('📅',"Paste Here")} <b>آمار امروز</b>\n"
    f"{custom_emoji ('🥇',"Paste Here")} درآمد امروز: <b>{fmt (today_revenue )}</b> تومان\n"
    f"{custom_emoji ('🥇',"Paste Here")} سود خالص امروز: <b>{fmt (today_profit )}</b> تومان\n\n"
    f"{custom_emoji ('📊',"Paste Here")} <b>آمار کل</b>\n"
    f"{custom_emoji ('🥇',"Paste Here")} کل درآمد (فقط سفارش‌های تکمیل‌شده، نه واریزی‌ها): <b>{fmt (total_revenue )}</b> تومان\n"
    f"{custom_emoji ('🥇',"Paste Here")} درآمد خالص کل (سود): <b>{fmt (total_profit )}</b> تومان"
    )

def admin_daily_cardtocard_text ()->str :
    now_tehran =datetime .now (TEHRAN_TZ )
    today_start_ts =now_tehran .replace (hour =0 ,minute =0 ,second =0 ,microsecond =0 ).timestamp ()

    today_topups =[t for t in TOPUP_LOG if t .get ("ts",0 )>=today_start_ts ]
    today_total =sum (t .get ("amount",0 )for t in today_topups )
    today_count =len (today_topups )

    all_total =sum (t .get ("amount",0 )for t in TOPUP_LOG )
    all_count =len (TOPUP_LOG )

    return (
    f"{custom_emoji ('💳',"Paste Here")} <b>آمار کارت به کارت‌های امروز</b>\n\n"
    f"{custom_emoji ('🧾',"Paste Here")} تعداد تراکنش‌های امروز: <b>{fmt (today_count )}</b>\n"
    f"{custom_emoji ('💵',"Paste Here")} جمع مبلغ امروز: <b>{fmt (today_total )}</b> تومان\n\n"
    f"{custom_emoji ('📊',"Paste Here")} <b>مجموع کل (از ابتدا)</b>\n"
    f"{custom_emoji ('🧾',"Paste Here")} تعداد کل تراکنش‌ها: <b>{fmt (all_count )}</b>\n"
    f"{custom_emoji ('💵',"Paste Here")} جمع مبلغ کل: <b>{fmt (all_total )}</b> تومان\n\n"
    f"{custom_emoji ('⚠️',"Paste Here")} این آمار فقط رسیدهای کارت‌به‌کارت تایید‌شده رو حساب می‌کنه؛ "
    f"موجودی‌هایی که ادمین دستی به کاربر اضافه کرده توش نیست."
    )

def admin_balance_ranking_text ()->str :
    if not USERS :
        return ADMIN_VIEW_USERS_EMPTY_TEXT
    ranked =sorted (USERS .items (),key =lambda kv :kv [1 ].get ("balance",0 ),reverse =True )
    medals =[f"{custom_emoji ('🥇',"Paste Here")}",f"{custom_emoji ('🥈',"Paste Here")}",f"{custom_emoji ('🥉',"Paste Here")}"]
    lines =[]
    for i ,(uid ,udata )in enumerate (ranked [:50 ],start =1 ):
        name =USER_NAMES .get (uid ,"ناشناس")
        rank_icon =medals [i -1 ]if i <=3 else f"#{i }"
        lines .append (f"{rank_icon } {name } | {custom_emoji ('🆔',"Paste Here")} {uid } | {custom_emoji ('💰',"Paste Here")} {fmt (udata .get ('balance',0 ))} تومان")
    header =f"{custom_emoji ('🏆',"Paste Here")} رتبه‌بندی موجودی کاربران (تا ۵۰ نفر برتر)\n\n"
    return header +"\n".join (lines )


def admin_add_balance_ask_userid_text ()->str :
    return f"{custom_emoji ('🆔',"Paste Here")} آیدی عددی کاربری که می‌خوای بهش موجودی اضافه کنی رو بفرست:"

def admin_add_balance_ask_amount_text (uid :int )->str :
    return f"{custom_emoji ('👤',"Paste Here")} آیدی کاربر: {uid }\n\n{custom_emoji ('✏️',"Paste Here")} چقدر تومان می‌خوای به موجودیش اضافه کنی؟"

def admin_add_balance_done_text (uid :int ,amount :int ,new_balance :int )->str :
    return (
    f"{custom_emoji ('✅',"Paste Here")} مبلغ {fmt (amount )} تومان به موجودی کاربر {uid } اضافه شد.\n"
    f"{custom_emoji ('💰',"Paste Here")} موجودی جدید کاربر: {fmt (new_balance )} تومان"
    )

def user_balance_gift_text (amount :int )->str :
    return (
    f"{custom_emoji ('🥇',"Paste Here")} مدیر مهربان به شما مبلغ "
    f"{fmt (amount )} تومان بخشید {custom_emoji ('🥇',"Paste Here")}"
    )

def admin_add_balance_ask_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("برگشت",callback_data ="admin_panel_back",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ]])

def admin_block_user_ask_userid_text ()->str :
    return f"{custom_emoji ('👎',"Paste Here")} آیدی عددی کاربری که می‌خوای بلاک کنی رو بفرست:"


def admin_block_user_done_text (uid :int )->str :
    return f"{custom_emoji ('🚫',"Paste Here")} کاربر {uid } بلاک شد. از این به بعد هر پیامی بفرسته، پیام مسدودیت رو می‌بینه."


def admin_unblock_user_ask_userid_text ()->str :
    return f"{custom_emoji ('✅',"Paste Here")} آیدی عددی کاربری که می‌خوای آنبلاک کنی رو بفرست:"


def admin_unblock_user_done_text (uid :int )->str :
    return f"{custom_emoji ('✅',"Paste Here")} کاربر {uid } آنبلاک شد و دوباره می‌تونه از ربات استفاده کنه."


def admin_unblock_user_not_blocked_text (uid :int )->str :
    return f"{custom_emoji ('⚠️',"Paste Here")} کاربر {uid } توی لیست بلاک‌شده‌ها نبود."


def admin_block_user_ask_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("برگشت",callback_data ="admin_panel_back",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ]])


def admin_unblock_user_ask_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("برگشت",callback_data ="admin_panel_back",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ]])


def admin_sub_balance_ask_userid_text ()->str :
    return f"{custom_emoji ('🆔',"Paste Here")} آیدی عددی کاربری که می‌خوای از موجودیش کم کنی رو بفرست:"

def admin_sub_balance_ask_amount_text (uid :int )->str :
    return f"{custom_emoji ('👤',"Paste Here")} آیدی کاربر: {uid }\n\n{custom_emoji ('✏️',"Paste Here")} چقدر تومان می‌خوای از موجودیش کم کنی؟"

def admin_sub_balance_confirm_text (uid :int ,amount :int ,current_balance :int )->str :
    return (
    f"{custom_emoji ('⚠️',"Paste Here")} لطفا اطلاعات زیر رو بررسی و تایید کن:\n\n"
    f"{custom_emoji ('👤',"Paste Here")} آیدی کاربر: {uid }\n"
    f"{custom_emoji ('💰',"Paste Here")} موجودی فعلی: {fmt (current_balance )} تومان\n"
    f"{custom_emoji ('💸',"Paste Here")} مبلغ کاهش: {fmt (amount )} تومان\n\n"
    f"آیا مطمئن هستید؟"
    )

def admin_sub_balance_done_text (uid :int ,amount :int ,new_balance :int )->str :
    return (
    f"{custom_emoji ('✅',"Paste Here")} مبلغ {fmt (amount )} تومان از موجودی کاربر {uid } کم شد.\n"
    f"{custom_emoji ('💰',"Paste Here")} موجودی جدید کاربر: {fmt (new_balance )} تومان"
    )

def admin_sub_balance_insufficient_text (uid :int ,amount :int ,current_balance :int )->str :
    return (
    f"{custom_emoji ('❌',"Paste Here")} موجودی کاربر {uid } کافی نیست و عملیات انجام نشد.\n"
    f"{custom_emoji ('💰',"Paste Here")} موجودی فعلی: {fmt (current_balance )} تومان\n"
    f"{custom_emoji ('💸',"Paste Here")} مبلغ درخواستی برای کاهش: {fmt (amount )} تومان"
    )

def admin_sub_balance_cancel_text ()->str :
    return f"{custom_emoji ('❌',"Paste Here")} عملیات کاهش موجودی لغو شد."

def user_balance_deduct_text (amount :int )->str :
    return (
    f"{custom_emoji ('🥇',"Paste Here")} مدیر مهربان از موجودی شما مبلغ "
    f"{fmt (amount )} تومان کسر کرد. {custom_emoji ('🥇',"Paste Here")}"
    )

def admin_sub_balance_ask_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("برگشت",callback_data ="admin_panel_back",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ]])

def admin_sub_balance_confirm_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("تایید",callback_data ="admin_subbalance_confirm",icon_custom_emoji_id ="Paste Here",style ='success'),
    InlineKeyboardButton ("لغو",callback_data ="admin_subbalance_cancel",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ]])

def charg_receipt_text (amount :int ,balance :int )->str :
    return (
    f"{custom_emoji ('🧾',"Paste Here")} <b>فیش شارژ استارز</b>\n\n"
    f"{custom_emoji ('💫',"Paste Here")} مقدار شارژ شده: {fmt (amount )} استارز\n"
    f"{custom_emoji ('💰',"Paste Here")} موجودی فعلی استارز گیفت: {fmt (balance )} استارز\n\n"
    f"{custom_emoji ('ℹ️',"Paste Here")} سفارش‌های گیفت به‌صورت خودکار از همین موجودی کسر می‌شن."
    )

def admin_stars_price_text ()->str :
    return (
    f"{custom_emoji ('⭐️',"Paste Here")} قیمت فعلی هر ۱ استارز:\n\n{custom_emoji ('💰',"Paste Here")} {fmt (STARS_PRICE )} تومان\n\n"
    f"{custom_emoji ('ℹ️',"Paste Here")} این قیمت به‌صورت خودکار بر اساس قیمت تتر محاسبه می‌شه. "
    "برای تغییرش از بخش «درصد سود» استفاده کن."
    )

def admin_ask_stars_price_text ()->str :
    return f"{custom_emoji ('✏️',"Paste Here")} قیمت جدید هر ۱ استارز رو به تومان وارد کن:"

def admin_ton_price_text ()->str :
    price_per_tenth =round (TON_PRICE *MIN_TON )
    return (
    f"{custom_emoji ('💱',"Paste Here")} قیمت فعلی هر {MIN_TON } TON:\n\n{custom_emoji ('💰',"Paste Here")} {fmt (price_per_tenth )} تومان\n\n"
    f"{custom_emoji ('ℹ️',"Paste Here")} این قیمت به‌صورت خودکار بر اساس قیمت تتر محاسبه می‌شه. "
    "برای تغییرش از بخش «درصد سود» استفاده کن."
    )

def admin_ask_ton_price_text ()->str :
    return f"{custom_emoji ('✏️',"Paste Here")} قیمت جدید هر {MIN_TON } TON رو به تومان وارد کن:"

def admin_premium_price_text ()->str :
    return (
    f"{custom_emoji ('💎',"Paste Here")} قیمت‌های فعلی پرمیوم تلگرام:\n\n"
    f"{custom_emoji ('🔹',"Paste Here")} 3 ماهه:  {fmt (PREMIUM_PRICES ['3'])} تومان\n"
    f"{custom_emoji ('🔹',"Paste Here")} 6 ماهه:  {fmt (PREMIUM_PRICES ['6'])} تومان\n"
    f"{custom_emoji ('🔹',"Paste Here")} 12 ماهه:  {fmt (PREMIUM_PRICES ['12'])} تومان\n\n"
    f"{custom_emoji ('ℹ️',"Paste Here")} این قیمت‌ها به‌صورت خودکار بر اساس قیمت تتر محاسبه می‌شن. "
    "برای تغییرشون از بخش «درصد سود» استفاده کن."
    )

def admin_ask_premium_price_text (plan :str )->str :
    return f"{custom_emoji ('✏️',"Paste Here")} قیمت جدید پلن {plan } ماهه رو به تومان وارد کن:"

def admin_gift_price_detail_text (key :str )->str :
    return f"{gift_label (key )}\n\n{custom_emoji ('💰',"Paste Here")} قیمت فعلی: {fmt (GIFTS [key ]['price'])} تومان"

def admin_ask_gift_price_text (key :str )->str :
    return f"{custom_emoji ('✏️',"Paste Here")} قیمت جدید {gift_label (key )} رو به تومان وارد کن:"

def admin_profit_menu_text ()->str :
    return f"{custom_emoji ('📈',"Paste Here")} تغییر درصد سود محصولات\n\nمحصول مورد نظر رو انتخاب کن:"

def admin_profit_stars_text ()->str :
    pct =PROFIT_PERCENT ["stars"]
    base =BASE_STARS_PRICE *50
    profit_amt =round (base *pct /100 )
    sell =STARS_PRICE *50
    return (
    f"{custom_emoji ('⭐️',"Paste Here")} درصد سود استارز تلگرام\n\n"
    f"{custom_emoji ('📦',"Paste Here")} مقدار نمایشی: {STARS_MIN } استارز\n"
    f"{custom_emoji ('💵',"Paste Here")} قیمت پایه {STARS_MIN } استارز:  {fmt (base )} تومان\n"
    f"{custom_emoji ('📈',"Paste Here")} درصد سود فعلی: {pct }٪\n"
    f"{custom_emoji ('💰',"Paste Here")} مقدار سود:  {fmt (profit_amt )} تومان\n"
    f"{custom_emoji ('🏷',"Paste Here")} قیمت فروش {STARS_MIN } استارز:  {fmt (sell )} تومان"
    )

def admin_profit_ton_text ()->str :
    pct =PROFIT_PERCENT ["ton"]
    base =BASE_TON_PRICE
    profit_amt =round (base *pct /100 )
    sell =TON_PRICE
    return (
    f"{custom_emoji ('💱',"Paste Here")} درصد سود ارز تون\n\n"
    f"{custom_emoji ('📦',"Paste Here")} مقدار نمایشی: ۱ TON\n"
    f"{custom_emoji ('💵',"Paste Here")} قیمت پایه ۱ TON:  {fmt (base )} تومان\n"
    f"{custom_emoji ('📈',"Paste Here")} درصد سود فعلی: {pct }٪\n"
    f"{custom_emoji ('💰',"Paste Here")} مقدار سود:  {fmt (profit_amt )} تومان\n"
    f"{custom_emoji ('🏷',"Paste Here")} قیمت فروش ۱ TON:  {fmt (sell )} تومان"
    )

def admin_profit_gift_text ()->str :
    pct =PROFIT_PERCENT ["gift"]
    base_per_star =BASE_STARS_PRICE
    sell_per_star =GIFT_STAR_PRICE
    profit_amt =sell_per_star -base_per_star
    return (
    f"{custom_emoji ('🎀',"Paste Here")} درصد سود گیفت استارز\n\n"
    f"{custom_emoji ('📦',"Paste Here")} مقدار نمایشی: هر استارز گیفت\n"
    f"{custom_emoji ('💵',"Paste Here")} قیمت پایه هر استارز:  {fmt (base_per_star )} تومان\n"
    f"{custom_emoji ('📈',"Paste Here")} درصد سود فعلی: {pct }٪\n"
    f"{custom_emoji ('💰',"Paste Here")} مقدار سود هر استارز:  {fmt (profit_amt )} تومان\n"
    f"{custom_emoji ('🏷',"Paste Here")} قیمت فروش هر استارز گیفت:  {fmt (sell_per_star )} تومان\n\n"
    f"{custom_emoji ('⚙️',"Paste Here")} این درصد روی قیمت همه گیفت‌ها اعمال می‌شود."
    )

def admin_profit_premium_text ()->str :
    pct =PROFIT_PERCENT ["premium"]
    lines =[]
    for plan ,base in BASE_PREMIUM_PRICES .items ():
        sell =PREMIUM_PRICES [plan ]
        profit_amt =sell -base
        lines .append (f"{custom_emoji ('🔹',"Paste Here")} {plan } ماهه: {fmt (base )} ← {fmt (sell )} تومان (+{fmt (profit_amt )})")
    return (
    f"{custom_emoji ('💎',"Paste Here")} درصد سود پرمیوم تلگرام\n\n"
    f"{custom_emoji ('📈',"Paste Here")} درصد سود فعلی: {pct }٪\n\n"
    +"\n".join (lines )
    )

def admin_ask_profit_text (product_fa :str )->str :
    return f"{custom_emoji ('✏️',"Paste Here")} درصد سود جدید {product_fa } رو وارد کن (فقط عدد، بدون %):"

def admin_affiliate_menu_text ()->str :
    total_affiliates =len (AFFILIATES )
    total_wallet =sum (a .get ("wallet",0 )for a in AFFILIATES .values ())
    total_commission =sum (a .get ("total_commission",0 )for a in AFFILIATES .values ())
    total_invited =sum (a .get ("invited",0 )for a in AFFILIATES .values ())
    total_purchases =sum (a .get ("purchases",0 )for a in AFFILIATES .values ())
    return (
    f"{custom_emoji ('🥇',"Paste Here")} <b>مدیریت سیستم افیلیت</b>\n\n"
    f"{custom_emoji ('📈',"Paste Here")} درصد پورسانت فعلی (از سود سفارش): <b>{fmt (AFFILIATE_COMMISSION_PERCENT )}٪</b>\n\n"
    f"{custom_emoji ('👥',"Paste Here")} تعداد افیلیت‌های فعال: <b>{fmt (total_affiliates )}</b>\n"
    f"{custom_emoji ('🥇',"Paste Here")} کاربران جذب‌شده در کل: <b>{fmt (total_invited )}</b> نفر\n"
    f"{custom_emoji ('🥇',"Paste Here")} خریدهای موفق در کل: <b>{fmt (total_purchases )}</b>\n"
    f"{custom_emoji ('💰',"Paste Here")} مجموع پورسانت پرداختی: <b>{fmt (total_commission )}</b> تومان\n"
    f"{custom_emoji ('👛',"Paste Here")} مجموع موجودی قابل برداشت افیلیت‌ها: <b>{fmt (total_wallet )}</b> تومان"
    )

def admin_ask_affiliate_percent_text ()->str :
    return f"{custom_emoji ('✏️',"Paste Here")} درصد جدید پورسانت افیلیت (از سود سفارش) رو وارد کن (فقط عدد، بدون %):"

def admin_affiliate_percent_set_text (percent )->str :
    return f"{custom_emoji ('✅',"Paste Here")} درصد پورسانت افیلیت به <b>{fmt (percent )}٪</b> تغییر کرد."

def admin_affiliate_list_text ()->str :
    if not AFFILIATES :
        return f"{custom_emoji ('🧾',"Paste Here")} هنوز هیچ افیلیتی پورسانتی جذب نکرده."
    ranked =sorted (AFFILIATES .items (),key =lambda kv :kv [1 ].get ("total_commission",0 ),reverse =True )
    medals =[f"{custom_emoji ('🥇',"Paste Here")}",f"{custom_emoji ('🥈',"Paste Here")}",f"{custom_emoji ('🥉',"Paste Here")}"]
    lines =[]
    for i ,(uid ,a )in enumerate (ranked [:50 ],start =1 ):
        name =USER_NAMES .get (uid ,"ناشناس")
        rank_icon =medals [i -1 ]if i <=3 else f"#{i }"
        lines .append (
        f"{rank_icon } {name } | {custom_emoji ('🆔',"Paste Here")} {uid } | "
        f"{custom_emoji ('👥',"Paste Here")} {fmt (a .get ('invited',0 ))} نفر | "
        f"{custom_emoji ('👛',"Paste Here")} {fmt (a .get ('wallet',0 ))} تومان"
        )
    header =f"{custom_emoji ('🏆',"Paste Here")} برترین افیلیت‌ها (تا ۵۰ نفر)\n\n"
    return header +"\n".join (lines )

def admin_ton_text (user ,amount ,wallet ,memo ,price ,order_id ,tx_hash :str ="-")->str :
    uname =f"@{user .username }"if user .username else "---"
    return (
    f"{custom_emoji ('🛒',"Paste Here")} سفارش جدید - خرید ارز تون\n\n"
    f"{custom_emoji ('👤',"Paste Here")} کاربر: {user .full_name } ({uname })\n"
    f"{custom_emoji ('🆔',"Paste Here")} آیدی عددی: {user .id }\n"
    f"{custom_emoji ('💫',"Paste Here")} مقدار: {amount } TON\n"
    f"{custom_emoji ('🏦',"Paste Here")} آدرس ولت:\n<code>{wallet }</code>\n"
    f"{custom_emoji ('💬',"Paste Here")} ممو: {memo }\n"
    f"{custom_emoji ('💰',"Paste Here")} مبلغ پرداخت‌شده: {fmt (price )} تومان\n"
    f"{custom_emoji ('🔢',"Paste Here")} کد پیگیری: {order_id }\n"
    f"{custom_emoji ('🥇',"Paste Here")} Hash: {tx_hash }"
    )

def insufficient_text (shortfall :int )->str :
    return (
    f"{custom_emoji ('😲',"Paste Here")} برای ادامه خرید مبلغ کمبود شما {fmt (shortfall )} تومان است. "
    "یکی از روش های زیر را برای شارژ سریع انتخاب کنید:"
    )

def wallet_text (balance :int )->str :
    return (
    f"{custom_emoji ('🔕',"Paste Here")} <b>کیف پول شما</b>\n\n"
    f"{custom_emoji ('💰',"Paste Here")} <b>موجودی فعلی:</b> {fmt (balance )} تومان {custom_emoji ('❤️',"Paste Here")}\n\n"
    "موجودی حساب شما آماده استفاده است. می‌توانید از آن برای ثبت سفارش و پرداخت سریع، بدون نیاز به پرداخت مجدد استفاده کنید\n\n"
    f"{custom_emoji ('➕',"Paste Here")} برای افزایش موجودی، کافی است روی دکمه <b>«افزایش موجودی»</b> در پایین صفحه کلیک کنید. {custom_emoji ('✅',"Paste Here")}"
    )

def toman_payment_text ()->str :
    return (
    f"{custom_emoji ('🫶',"Paste Here")} <b>پرداخت تومانی</b>\n\n"
    f"لطفاً مبلغی که قصد دارید به کیف پول خود اضافه کنید را <b>به تومان</b> وارد کنید {custom_emoji ('🙏',"Paste Here")}\n\n"
    f"{custom_emoji ('✍️',"Paste Here")} فقط عدد ارسال کنید"
    )

def card_verification_prompt_text (amount :int )->str :
    return (
    f"{custom_emoji ('🥇',"Paste Here")} <b>احراز مالکیت کارت بانکی</b> {custom_emoji ('🥇',"Paste Here")}\n\n"
    f"{custom_emoji ('⚠️',"Paste Here")} برای واریزهای بالای {fmt (CARD_VERIFICATION_THRESHOLD )} تومان، لازمه یک‌بار مالکیت کارتت رو تایید کنیم.\n"
    "این کار فقط یک‌بار انجام میشه و بعدش برای همیشه حذف میشه.\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} یک عکس واضح از روی کارت بانکی‌ت که باهاش واریز می‌کنی بفرست.\n"
    f"{custom_emoji ('🥇',"Paste Here")} فقط ۴ رقم آخر کارت باید دیده بشه؛ بقیه ارقام رو با انگشت یا کاغذ بپوشون.\n"
    f"{custom_emoji ('🥇',"Paste Here")} نام صاحب کارت باید روی کارت خوانا باشه.\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} یه کاغذ هم کنار کارت بگیر که روش دستی نوشته باشی:\n"
    "«با رضایت خودم پول رو واریز کردم»\n"
    "و زیرش نام و نام خانوادگی‌ت رو بنویس.\n\n"
    "بعد از تایید توسط پشتیبانی، خودکار به مرحله پرداخت برمی‌گردی."
    )

def admin_card_verification_caption (user ,amount :int ,req_id :str )->str :
    uname =f"@{user .username }"if user .username else "---"
    return (
    f"{custom_emoji ('🧾',"Paste Here")} درخواست احراز مالکیت کارت بانکی\n\n"
    f"{custom_emoji ('👤',"Paste Here")} کاربر: {user .full_name } ({uname })\n"
    f"{custom_emoji ('🆔',"Paste Here")} آیدی عددی: {user .id }\n"
    f"{custom_emoji ('💸',"Paste Here")} مبلغ واریزی در انتظار: {fmt (amount )} تومان\n"
    f"{custom_emoji ('🔢',"Paste Here")} شماره درخواست: {req_id }\n\n"
    f"{custom_emoji ('⚠️',"Paste Here")} مطمئن شو فقط ۴ رقم آخر کارت دیده میشه و نام صاحب کارت خواناست."
    )

def card_verification_approved_text ()->str :
    return f"{custom_emoji ('✅',"Paste Here")} مالکیت کارتت تایید شد. الان می‌تونی واریزت رو ادامه بدی."

def card_verification_rejected_text ()->str :
    return f"متاسفانه احراز کارتت تایید نشد {custom_emoji ('✋',"Paste Here")}\nلطفا یه عکس واضح‌تر بفرست که فقط ۴ رقم آخر و نام صاحب کارت توش دیده بشه."

def card_details_text (amount :int )->str :
    return (
    f"{custom_emoji ('🥇',"Paste Here")} <b>اطلاعیه پرداخت</b> {custom_emoji ('🥇',"Paste Here")}\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} <b>مبلغ قابل پرداخت:</b>  {fmt (amount )} تومان\n"
    f"{custom_emoji ('🥇',"Paste Here")} <b>مجموع واریزی امروز:</b> 0 تومان\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} <b>اطلاعات حساب مقصد:</b>\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} <b>شماره کارت:</b> \n<code>{CARD_NUMBER }</code>\n"
    f"{custom_emoji ('🥇',"Paste Here")} <b>نام صاحب حساب:</b> {CARD_HOLDER }\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} <b>راهنمای پرداخت:</b>\n"
    "مبلغ فوق را از طریق کارت به کارت واریز نمایید.\n"
    f"رسید پرداخت را نگهداری کنید. {custom_emoji ('🥇',"Paste Here")}\n\n"
    "تصویر رسید را برای بررسی ارسال نمایید.\n"
    f"پرداخت شما پس از بررسی تأیید خواهد شد. {custom_emoji ('🥇',"Paste Here")}"
    )

def crypto_details_text (amount :int ,ton_amount :float ,memo :str )->str :
    return (
    f"{custom_emoji ('🥇',"Paste Here")} <b>اطلاعیه پرداخت ارز دیجیتال</b> {custom_emoji ('🥇',"Paste Here")}\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} <b>مبلغ قابل پرداخت:</b>  {fmt (amount )} تومان\n"
    f"{custom_emoji ('🥇',"Paste Here")} <b>معادل:</b> {ton_amount } TON\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} <b>اطلاعات ولت مقصد:</b>\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} <b>آدرس ولت TON:</b> \n<code>{ADMIN_TON_WALLET_ADDRESS }</code>\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} <b>کامنت (ممو) الزامی تراکنش:</b>\n<code>{memo }</code>\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} <b>راهنمای پرداخت:</b>\n"
    f"دقیقاً {ton_amount } TON به آدرس بالا واریز کن و کد بالا رو عیناً به‌عنوان کامنت/ممو تراکنش وارد کن. بدون این کد، واریز شناسایی و شارژ نمیشه.\n\n"
    f"پس از انجام واریز روی دکمه «چک کن» بزنید تا موجودی شما به‌صورت خودکار شارژ شود. {custom_emoji ('🥇',"Paste Here")}"
    )

def crypto_admin_notify_text (user ,amount :int ,ton_amount :float )->str :
    uname =f"@{user .username }"if user .username else "---"
    return (
    f"{custom_emoji ('🧾',"Paste Here")} شارژ خودکار حساب با ارز دیجیتال\n\n"
    f"{custom_emoji ('👤',"Paste Here")} کاربر: {user .full_name } ({uname })\n"
    f"{custom_emoji ('🆔',"Paste Here")} آیدی عددی: {user .id }\n"
    f"{custom_emoji ('💸',"Paste Here")} مبلغ: {fmt (amount )} تومان ({ton_amount } TON)\n"
    f"{custom_emoji ('✅',"Paste Here")} این سفارش به‌صورت خودکار تایید و اعمال شد."
    )

def admin_crypto_topup_caption (user ,amount :int ,ton_amount :float ,memo :str ,tx_hash :str ,req_id :str )->str :
    uname =f"@{user .username }"if user .username else "---"
    return (
    f"{custom_emoji ('🧾',"Paste Here")} درخواست شارژ ارز دیجیتال (تراکنش روی شبکه پیدا شد)\n\n"
    f"{custom_emoji ('👤',"Paste Here")} کاربر: {user .full_name } ({uname })\n"
    f"{custom_emoji ('🆔',"Paste Here")} آیدی عددی: {user .id }\n"
    f"{custom_emoji ('💸',"Paste Here")} مبلغ: {fmt (amount )} تومان ({ton_amount } TON)\n"
    f"{custom_emoji ('💬',"Paste Here")} ممو: {memo }\n"
    f"{custom_emoji ('🔗',"Paste Here")} هش تراکنش: <code>{tx_hash }</code>\n"
    f"{custom_emoji ('🔢',"Paste Here")} شماره درخواست: {req_id }\n\n"
    f"{custom_emoji ('⚠️',"Paste Here")} این واریز روی شبکه TON پیدا شده ولی هنوز تایید نشده. لطفا بررسی و تایید/رد کن."
    )

def crypto_awaiting_admin_text (memo :str )->str :
    return (
    f"{custom_emoji ('⏳',"Paste Here")} تراکنش با کد {memo } روی شبکه پیدا شد.\n"
    f"درخواست برای تایید نهایی به پشتیبانی ارسال شد؛ بعد از تایید، موجودی شما شارژ می‌شود."
    )

def admin_topup_caption (user ,amount :int ,req_id :str )->str :
    uname =f"@{user .username }"if user .username else "---"
    return (
    f"{custom_emoji ('🧾',"Paste Here")} درخواست افزایش موجودی جدید\n\n"
    f"{custom_emoji ('👤',"Paste Here")} کاربر: {user .full_name } ({uname })\n"
    f"{custom_emoji ('🆔',"Paste Here")} آیدی عددی: {user .id }\n"
    f"{custom_emoji ('💸',"Paste Here")} مبلغ: {fmt (amount )} تومان\n"
    f"{custom_emoji ('🔢',"Paste Here")} شماره درخواست: {req_id }"
    )

def approved_text (balance :int )->str :
    return (
    f"{custom_emoji ('🔥',"Paste Here")} مشتری عزیز\n\n"
    f"{custom_emoji ('🛍',"Paste Here")} رسید شما افزایش موجودی شما با موفقیت تایید شد\n"
    f"موجودی شما:  {fmt (balance )} تومان"
    )

def rejected_text ()->str :
    return f"متاسفانه رسیدت رد شد {custom_emoji ('✋',"Paste Here")}"

def account_text (user )->str :
    u =get_user (user .id )
    name =user .full_name or (f"@{user .username }"if user .username else "بدون نام")
    last5 =u ["orders"][-5 :][::-1 ]
    if last5 :
        orders_block ="\n".join (last5 )
    else :
        orders_block ="<blockquote>هنوز سفارشی ثبت نکرده‌اید</blockquote>"
    return (
    f"{custom_emoji ('👤',"Paste Here")} حساب کاربری شما\n\n"
    f"{custom_emoji ('✈️',"Paste Here")} نام : {name }\n"
    f"{custom_emoji ('✈️',"Paste Here")} آیدی عددی : {user .id }\n\n"
    f"{custom_emoji ('⭐️',"Paste Here")} زیر مجموعه های شما : {u ['referrals']} نفر\n\n"
    f"{custom_emoji ('😀',"Paste Here")} آخرین سفارش شما:\n"
    f"{orders_block }\n\n"
    f"{custom_emoji ('💵',"Paste Here")} موجودی شما:  {fmt (u ['balance'])} تومان\n"
    f"{custom_emoji ('👛',"Paste Here")} تخفیف شانسی:  {fmt (u ['discount_balance'])} تومان"
    )

def account_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("آنالیزم کن",callback_data ="account_analyze",icon_custom_emoji_id ="Paste Here",style ='primary')],
    ])

def account_analyze_text (user )->str :
    u =get_user (user .id )
    name =user .full_name or (f"@{user .username }"if user .username else "بدون نام")
    orders =u ["orders"][::-1 ]

    total_spent =0
    for o in orders :
        m =re .search (r"مبلغ\s*([\d,]+)\s*تومان",o )
        if m :
            total_spent +=int (m .group (1 ).replace (",",""))

    if orders :
        activity_block ="\n".join (f"• {o }"for o in orders )
    else :
        activity_block ="<blockquote>هنوز فعالیتی ثبت نشده</blockquote>"

    return (
    f"{custom_emoji ('📊',"Paste Here")} آنالیز حساب کاربری شما\n\n"
    f"{custom_emoji ('✈️',"Paste Here")} نام : {name }\n"
    f"{custom_emoji ('🆔',"Paste Here")} آیدی عددی : {user .id }\n\n"
    f"{custom_emoji ('💵',"Paste Here")} موجودی فعلی : {fmt (u ['balance'])} تومان\n"
    f"{custom_emoji ('🧾',"Paste Here")} مجموع کل خرید‌ها : {fmt (total_spent )} تومان\n"
    f"{custom_emoji ('⭐️',"Paste Here")} زیر مجموعه های شما : {u ['referrals']} نفر\n\n"
    f"{custom_emoji ('😀',"Paste Here")} لیست کامل فعالیت‌ها ({len (orders )} مورد):\n"
    f"{activity_block }"
    )

def account_analyze_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("برگشت",callback_data ="account_back",icon_custom_emoji_id ="Paste Here",style ='danger')],
    ])

def referral_text (user )->str :
    u =get_user (user .id )
    link =f"https://t.me/{BOT_USERNAME }?start=ref_{user .id }"
    return (
    f"{custom_emoji ('🥇',"Paste Here")} زیرمجموعه‌گیری | Referral System \n\n"
    f"{custom_emoji ('😎',"Paste Here")} لینک اختصاصی شما :\n\n"
    f"{link }\n\n"
    f"{custom_emoji ('👥',"Paste Here")} زیرمجموعه‌ها : {u ['referrals']} نفر\n\n"
    f"با زیرمجموعه گیری به صورت شانسی روی محصولاتی که میخرید تخفیف ویژه دریافت میکنید ! {custom_emoji ('🕺',"Paste Here")}"
    )

def referral_notification_text (

invited_name :str ,
point_awarded :bool ,
total_referrals :int =0 ,
total_discount :int =0 ,
total_score :int =0 ,
)->str :
    text =(
    f"{custom_emoji ('🎉',"Paste Here")} یک زیرمجموعه جدید داری!\n\n"
    f"{custom_emoji ('👤',"Paste Here")} کاربر «{invited_name }» با لینک دعوت شما عضو ربات شد.\n\n"
    )
    if point_awarded :
        text +=f"{custom_emoji ('🏅',"Paste Here")} 1 امتیاز رفرال به امتیازهای شما اضافه شد.\n"
    text +=(
    "\n━━━━━━━━━━━━━━━━━\n"
    f"{custom_emoji ('👥',"Paste Here")} کل زیرمجموعه‌های شما: {total_referrals } نفر\n"
    f"{custom_emoji ('💸',"Paste Here")} موجودی تخفیف شما: {fmt (total_discount )} تومان\n"
    f"{custom_emoji ('🏅',"Paste Here")} امتیاز رفرال شما: {total_score }\n\n"
    f"{custom_emoji ('💡',"Paste Here")} هر خریدی که زیرمجموعه‌تون انجام بده، {REFERRAL_COMMISSION_PERCENT }٪ "
    "از مبلغ خرید به موجودی تخفیف شما اضافه میشه."
    )
    return text

def affiliate_panel_text (user )->str :
    stats =get_affiliate_stats (user .id )
    link =f"https://t.me/{BOT_USERNAME }?start=aff_{user .id }"
    return (
    f"{custom_emoji ('🥇',"Paste Here")} <b>پنل افیلیت (همکاری در فروش)</b>\n\n"
    f"{custom_emoji ('😎',"Paste Here")} لینک اختصاصی شما:\n\n"
    f"{link }\n\n"
    f"{custom_emoji ('👥',"Paste Here")} کاربران جذب‌شده: <b>{fmt (stats ['invited'])}</b> نفر\n"
    f"{custom_emoji ('🥇',"Paste Here")} تعداد خریدهای موفق: <b>{fmt (stats ['purchases'])}</b>\n"
    f"{custom_emoji ('💰',"Paste Here")} مجموع پورسانت کسب‌شده: <b>{fmt (stats ['total_commission'])}</b> تومان\n"
    f"{custom_emoji ('👛',"Paste Here")} موجودی قابل برداشت: <b>{fmt (stats ['wallet'])}</b> تومان\n\n"
    f"{custom_emoji ('💡',"Paste Here")} با هر خرید موفقی که از طریق لینک شما انجام بشه، "
    f"{fmt (AFFILIATE_COMMISSION_PERCENT )}٪ از سود اون سفارش (نه از مبلغ کل) به کیف‌پول افیلیت شما اضافه می‌شه."
    )

def affiliate_history_text (user )->str :
    stats =get_affiliate_stats (user .id )
    history =list (reversed (stats .get ("history",[])))[:20 ]
    if not history :
        return f"{custom_emoji ('🧾',"Paste Here")} هنوز هیچ پورسانتی ثبت نشده."
    lines =[]
    for h in history :
        dt =datetime .fromtimestamp (h .get ("ts",time .time ()),TEHRAN_TZ ).strftime ("%Y/%m/%d %H:%M")
        lines .append (
        f"{custom_emoji ('🥇',"Paste Here")} {fmt (h .get ('amount',0 ))} تومان | "
        f"{custom_emoji ('🆔',"Paste Here")} سفارش {h .get ('order_id','-')} | {dt }"
        )
    header =f"{custom_emoji ('🧾',"Paste Here")} <b>تاریخچه پورسانت‌های افیلیت</b> (۲۰ مورد آخر)\n\n"
    return header +"\n".join (lines )

def referral_reward_select_text ()->str :
    return f"{custom_emoji ('🎁',"Paste Here")} یکی از گیفت‌های زیر رو به عنوان جایزه رفرال انتخاب کن:"

def referral_reward_invoice_text (key :str ,username :str )->str :
    return (
    f"{custom_emoji ('🎁',"Paste Here")} فاکتور جایزه رفرال\n\n"
    f"{custom_emoji ('💫',"Paste Here")} جایزه: {gift_label (key )}\n"
    f"{custom_emoji ('📎',"Paste Here")} یوزر دریافت‌کننده: {username }\n"
    f"{custom_emoji ('🏅',"Paste Here")} امتیاز مصرفی: {REFERRAL_POINTS_REQUIRED }\n"
    f"{custom_emoji ('💰',"Paste Here")} مبلغ قابل پرداخت: رایگان {custom_emoji ('🎁',"Paste Here")}\n\n"
    f"{custom_emoji ('🍾',"Paste Here")} در صورتی که جزئیات بالا مورد تأیید شماست \n\n"
    f"روی دکمه «تأیید {custom_emoji ('✅',"Paste Here")}» کلیک کنید."
    )

def referral_reward_success_text (key :str ,username :str ,order_id :str )->str :
    return (
    f"{custom_emoji ('✅',"Paste Here")} جایزه رفرال شما با موفقیت ثبت شد!\n\n"
    f"{custom_emoji ('🎁',"Paste Here")} جایزه: {gift_label (key )}\n"
    f"{custom_emoji ('📎',"Paste Here")} یوزر دریافت‌کننده: {username }\n"
    f"{custom_emoji ('💰',"Paste Here")} مبلغ پرداختی: رایگان {custom_emoji ('🎁',"Paste Here")}\n"
    f"{custom_emoji ('🔑',"Paste Here")} کد پیگیری سفارش : {order_id }\n\n"
    f"{custom_emoji ('⏳',"Paste Here")} سفارش شما در حال پردازش است و به‌زودی وضعیت آن از طریق ربات اطلاع‌رسانی خواهد شد.\n\n"
    f"{custom_emoji ('🙏',"Paste Here")} از همراهی شما سپاسگزاریم."
    )

def admin_referral_reward_text (user ,key :str ,username :str ,order_id :str )->str :
    uname =f"@{user .username }"if user .username else "---"
    return (
    f"{custom_emoji ('🎁',"Paste Here")} سفارش جدید - جایزه رفرال (رایگان)\n\n"
    f"{custom_emoji ('👤',"Paste Here")} کاربر: {user .full_name } ({uname })\n"
    f"{custom_emoji ('🆔',"Paste Here")} آیدی عددی: {user .id }\n"
    f"{custom_emoji ('🎁',"Paste Here")} گیفت: {gift_label (key )}\n"
    f"{custom_emoji ('📎',"Paste Here")} یوزر دریافت‌کننده: {username }\n"
    f"{custom_emoji ('🔢',"Paste Here")} کد پیگیری: {order_id }"
    )

def referral_reward_done_text (key :str ,username :str ,order_id :str )->str :
    return (
    f"{custom_emoji ('✅',"Paste Here")} جایزه رفرال شما با موفقیت انجام شد {custom_emoji ('🎉',"Paste Here")}\n\n"
    f"{custom_emoji ('☝️',"Paste Here")}اطلاعات سفارش:\n\n"
    f"{custom_emoji ('ℹ️',"Paste Here")} نوع خدمات: جایزه رفرال\n"
    f"{custom_emoji ('🎁',"Paste Here")} گیفت: {gift_label (key )}\n"
    f"{custom_emoji ('📎',"Paste Here")} یوزر دریافت‌کننده: {username }\n"
    f"{custom_emoji ('💳',"Paste Here")} مبلغ نهایی پرداخت شده: رایگان {custom_emoji ('🎁',"Paste Here")}\n"
    f"{custom_emoji ('🔓',"Paste Here")} کد پیگیری سفارش: {order_id }\n\n"
    f"{custom_emoji ('😊',"Paste Here")} از همراهی شما سپاسگزاریم."
    )

def main_kb (is_admin :bool =False )->ReplyKeyboardMarkup :
    rows =[
    [KeyboardButton ("ثبت سفارش",icon_custom_emoji_id ="Paste Here",style ="success")],
    [
    KeyboardButton ("شارژ حساب",icon_custom_emoji_id ="Paste Here",style ="primary"),
    KeyboardButton ("حساب کاربری",icon_custom_emoji_id ="Paste Here",style ="primary"),
    ],
    [KeyboardButton ("پیگیری سفارش",icon_custom_emoji_id ="Paste Here",style ="danger")],
    [
    KeyboardButton ("پشتیبانی",icon_custom_emoji_id ="Paste Here",style ="primary"),
    KeyboardButton ("زیر مجموعه گیری",icon_custom_emoji_id ="Paste Here",style ="primary"),
    ],
    [KeyboardButton ("افیلیت",icon_custom_emoji_id ="Paste Here",style ="danger")],
    ]
    if is_admin :
        rows .append ([KeyboardButton ("پنل ادمین",icon_custom_emoji_id ="Paste Here",style ="primary")])
    return ReplyKeyboardMarkup (rows ,resize_keyboard =True )

def product_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [
    InlineKeyboardButton ("استارز تلگرام",callback_data ="product_stars",icon_custom_emoji_id ="Paste Here",style ='primary'),
    InlineKeyboardButton ("پریمیوم تلگرام",callback_data ="product_premium",icon_custom_emoji_id ="Paste Here",style ='primary'),
    ],
    [
    InlineKeyboardButton ("گیفت استارز",callback_data ="product_gift_stars",icon_custom_emoji_id ="Paste Here",style ='primary'),
    InlineKeyboardButton ("خرید ارز تون",callback_data ="product_buy_ton",icon_custom_emoji_id ="Paste Here",style ='primary'),
    ],
    [InlineKeyboardButton ("گیو‌اوی استارزی",callback_data ="product_giveaway",icon_custom_emoji_id ="Paste Here",style ='primary')],
    [InlineKeyboardButton ("شارژ تون بالانس",callback_data ="product_tonbal",icon_custom_emoji_id ="Paste Here",style ='primary')],
    [InlineKeyboardButton ("برگشت",callback_data ="back_to_welcome",icon_custom_emoji_id ="Paste Here",style ='danger')],
    ])

def premium_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [
    InlineKeyboardButton ("3 ماه",callback_data ="premium_3",style ='primary'),
    InlineKeyboardButton ("6 ماه",callback_data ="premium_6",style ='primary'),
    InlineKeyboardButton ("12 ماه",callback_data ="premium_12",style ='primary'),
    ],
    [InlineKeyboardButton ("برگشت",callback_data ="back_to_products",icon_custom_emoji_id ="Paste Here",style ='danger')],
    ])

GIVEAWAY_STAR_OPTIONS =[1000 ,2000 ,3000 ,4000 ]

def giveaway_plan_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [
    InlineKeyboardButton ("1000 استارزی",callback_data ="giveaway_1000",icon_custom_emoji_id ="Paste Here",style ='primary'),
    InlineKeyboardButton ("2000 استارزی",callback_data ="giveaway_2000",icon_custom_emoji_id ="Paste Here",style ='primary'),
    ],
    [
    InlineKeyboardButton ("3000 استارزی",callback_data ="giveaway_3000",icon_custom_emoji_id ="Paste Here",style ='primary'),
    InlineKeyboardButton ("4000 استارزی",callback_data ="giveaway_4000",icon_custom_emoji_id ="Paste Here",style ='primary'),
    ],
    [InlineKeyboardButton ("برگشت",callback_data ="back_to_products",icon_custom_emoji_id ="Paste Here",style ='danger')],
    ])

def giveaway_ask_channel_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("برگشت",callback_data ="product_giveaway",icon_custom_emoji_id ="Paste Here",style ='danger')],
    ])

def giveaway_invoice_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("تأیید ✔️",callback_data ="giveaway_invoice_confirm",icon_custom_emoji_id ="Paste Here",style ='success')],
    [
    InlineKeyboardButton ("کد تخفیف دارم",callback_data ="invoice_enter_discount_code",icon_custom_emoji_id ="Paste Here",style ='primary'),
    InlineKeyboardButton ("کنسل",callback_data ="giveaway_invoice_cancel",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ],
    ])

def ask_username_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton (" برای خودم",callback_data ="username_self",icon_custom_emoji_id ="Paste Here",style ='primary')],
    [InlineKeyboardButton ("برگشت",callback_data ="back_to_premium",icon_custom_emoji_id ="Paste Here",style ='danger')],
    ])

def terms_confirm_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("تایید میکنم",callback_data ="terms_confirmed",icon_custom_emoji_id ="Paste Here",style ='success')],
    ])

def confirm_username_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("بله",icon_custom_emoji_id ="Paste Here",callback_data ="confirm_yes",style ='success'),
    InlineKeyboardButton ("خیر",icon_custom_emoji_id ="Paste Here",callback_data ="confirm_no",style ='danger'),
    ]])

def invoice_kb (discount_applied :bool =False )->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("تایید",callback_data ="invoice_confirm",icon_custom_emoji_id ="Paste Here",style ='success')],
    [
    InlineKeyboardButton ("کد تخفیف دارم",callback_data ="invoice_enter_discount_code",icon_custom_emoji_id ="Paste Here",style ='primary'),
    InlineKeyboardButton ("کنسل",callback_data ="invoice_cancel",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ],
    ])


def discount_code_back_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("برگشت",callback_data ="invoice_discount_back",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ]])

def insufficient_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("کارت به کارت",callback_data ="topup_from_invoice",icon_custom_emoji_id ="Paste Here",style ='primary')],
    [InlineKeyboardButton ("برگشت به منو",callback_data ="back_to_products",icon_custom_emoji_id ="Paste Here",style ='danger')],
    ])

def wallet_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("افزایش موجودی",callback_data ="wallet_increase",style ='primary')],
    [InlineKeyboardButton ("برگشت",callback_data ="back_to_welcome",icon_custom_emoji_id ="Paste Here",style ='danger')],
    ])

def wallet_increase_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [
    InlineKeyboardButton ("پرداخت تومانی",icon_custom_emoji_id ="Paste Here",callback_data ="topup_from_wallet",style ='success'),
    InlineKeyboardButton ("پرداخت ارز دیجیتال",icon_custom_emoji_id ="Paste Here",callback_data ="topup_crypto_from_wallet",style ='success'),
    ],
    [InlineKeyboardButton ("برگشت",callback_data ="wallet_back",icon_custom_emoji_id ="Paste Here",style ='danger')],
    ])

def toman_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("برگشت",callback_data ="topup_back",icon_custom_emoji_id ="Paste Here",style ='danger')]
    ])

def crypto_amount_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("برگشت",callback_data ="crypto_topup_back",icon_custom_emoji_id ="Paste Here",style ='danger')]
    ])

def crypto_details_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("برگشت",callback_data ="crypto_details_back",icon_custom_emoji_id ="Paste Here",style ='danger'),
    InlineKeyboardButton ("چک کن",callback_data ="crypto_topup_check",icon_custom_emoji_id ="Paste Here",style ='success'),
    ]])

def card_details_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("برگشت",callback_data ="card_back",icon_custom_emoji_id ="Paste Here",style ='danger'),
    InlineKeyboardButton ("ارسال رسید",callback_data ="send_receipt",icon_custom_emoji_id ="Paste Here",style ='success'),
    ]])

def receipt_prompt_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("برگشت",callback_data ="receipt_back",icon_custom_emoji_id ="Paste Here",style ='danger')]
    ])

def card_verification_prompt_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("برگشت",callback_data ="cardverify_back",icon_custom_emoji_id ="Paste Here",style ='danger')]
    ])

def admin_card_verification_kb (req_id :str )->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("تایید",icon_custom_emoji_id ="Paste Here",callback_data =f"cardverify_approve_{req_id }",style ='success'),
    InlineKeyboardButton ("رد",icon_custom_emoji_id ="Paste Here",callback_data =f"cardverify_reject_{req_id }",style ='danger'),
    ]])

def admin_topup_kb (req_id :str )->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("تایید",icon_custom_emoji_id ="Paste Here",callback_data =f"topup_approve_{req_id }",style ='success'),
    InlineKeyboardButton ("رد",icon_custom_emoji_id ="Paste Here",callback_data =f"topup_reject_{req_id }",style ='danger'),
    ]])

def admin_order_kb (order_id :str )->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("انجام شد",icon_custom_emoji_id ="Paste Here",callback_data =f"order_done_{order_id }",style ='success'),
    ]])

def pending_link_kb (order_id :str )->InlineKeyboardMarkup :






    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("نمایش لینک تراکنش (تایید در گروه)",callback_data =f"reveal_link_{order_id }",icon_custom_emoji_id ="Paste Here")],
    [InlineKeyboardButton ("انجام شد",icon_custom_emoji_id ="Paste Here",callback_data =f"order_done_{order_id }",style ='success')],
    ])

def buy_product_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("ثبت سفارش",callback_data ="back_to_products",icon_custom_emoji_id ="Paste Here",style ='success'),
    ]])

def ton_back_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("برگشت",callback_data ="back_to_products",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ]])

def ton_wallet_back_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("برگشت",callback_data ="ton_back_to_amount",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ]])

def ton_memo_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("بله، کامنت دارم",icon_custom_emoji_id ="Paste Here",callback_data ="ton_memo_yes",style ='success')],
    [InlineKeyboardButton ("رد کردن",icon_custom_emoji_id ="Paste Here",callback_data ="ton_memo_skip",style ='danger')],
    [InlineKeyboardButton ("برگشت",callback_data ="ton_memo_back",icon_custom_emoji_id ="Paste Here",style ='danger')],
    ])

def ton_memo_input_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("برگشت",callback_data ="ton_memo_input_back",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ]])

def ton_invoice_kb (discount_applied :bool =False )->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("تایید",callback_data ="ton_invoice_confirm",icon_custom_emoji_id ="Paste Here",style ='success')],
    [
    InlineKeyboardButton ("کد تخفیف دارم",callback_data ="invoice_enter_discount_code",icon_custom_emoji_id ="Paste Here",style ='primary'),
    InlineKeyboardButton ("کنسل",callback_data ="ton_invoice_cancel",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ],
    ])


def tonbal_back_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("برگشت",callback_data ="back_to_products",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ]])

def tonbal_username_back_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("برگشت",callback_data ="tonbal_back_to_amount",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ]])

def tonbal_confirm_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("بله",icon_custom_emoji_id ="Paste Here",callback_data ="tonbal_confirm_yes",style ='success'),
    InlineKeyboardButton ("خیر",icon_custom_emoji_id ="Paste Here",callback_data ="tonbal_confirm_no",style ='danger'),
    ]])

def tonbal_invoice_kb (discount_applied :bool =False )->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("تایید",callback_data ="tonbal_invoice_confirm",icon_custom_emoji_id ="Paste Here",style ='success')],
    [
    InlineKeyboardButton ("کد تخفیف دارم",callback_data ="invoice_enter_discount_code",icon_custom_emoji_id ="Paste Here",style ='primary'),
    InlineKeyboardButton ("کنسل",callback_data ="tonbal_invoice_cancel",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ],
    ])


def stars_back_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("براساس موجودی من بخر",callback_data ="stars_buy_by_balance",icon_custom_emoji_id ="Paste Here",style ='success')],
    [InlineKeyboardButton ("برگشت",callback_data ="back_to_products",icon_custom_emoji_id ="Paste Here",style ='danger')],
    ])

def stars_min_error_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("برگشت",callback_data ="back_to_products",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ]])

def ask_stars_username_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton (" برای خودم",callback_data ="stars_username_self",icon_custom_emoji_id ="Paste Here",style ='primary')],
    [InlineKeyboardButton ("برگشت",callback_data ="stars_back_to_amount",icon_custom_emoji_id ="Paste Here",style ='danger')],
    ])

def confirm_stars_username_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("بله",callback_data ="stars_confirm_yes",icon_custom_emoji_id ="Paste Here",style ='success'),
    InlineKeyboardButton ("خیر",callback_data ="stars_confirm_no",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ]])

def stars_invoice_kb (discount_applied :bool =False )->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("تایید",callback_data ="stars_invoice_confirm",icon_custom_emoji_id ="Paste Here",style ='success')],
    [
    InlineKeyboardButton ("کد تخفیف دارم",callback_data ="invoice_enter_discount_code",icon_custom_emoji_id ="Paste Here",style ='primary'),
    InlineKeyboardButton ("کنسل",callback_data ="stars_invoice_cancel",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ],
    ])


GIFT_BUTTON_COLORS =['success','primary','danger']

def _gift_button (key :str ,idx :int )->InlineKeyboardButton :
    g =GIFTS [key ]
    available =bool (g .get ("gift_id"))
    label =f"{g ['emoji']} {g ['name']} (⭐️ {g ['stars']})"if available else f"🚫 {g ['name']} (ناموجود)"
    style ='success'if available else 'danger'
    icon =g .get ("icon")
    if icon and available :
        return InlineKeyboardButton (label ,callback_data =f"gift_select_{key }",icon_custom_emoji_id =icon ,style =style )
    return InlineKeyboardButton (label ,callback_data =f"gift_select_{key }",style =style )

def gift_list_kb ()->InlineKeyboardMarkup :
    rows =[]
    keys =list (GIFTS .keys ())

    i =0
    while i <len (keys ):
        btn_a =_gift_button (keys [i ],i )
        if i +1 <len (keys ):
            btn_b =_gift_button (keys [i +1 ],i +1 )
            rows .append ([btn_a ,btn_b ])
            i +=2
        else :
            rows .append ([btn_a ])
            i +=1
    rows .append ([InlineKeyboardButton ("برگشت",callback_data ="back_to_products",icon_custom_emoji_id ="Paste Here",style ='danger')])
    return InlineKeyboardMarkup (rows )

def _giftcode_pick_button (key :str ,idx :int )->InlineKeyboardButton :
    g =GIFTS [key ]
    label =f"{g ['name']} (⭐️ {g ['stars']})"
    style =GIFT_BUTTON_COLORS [idx %len (GIFT_BUTTON_COLORS )]
    icon =g .get ("icon")
    if icon :
        return InlineKeyboardButton (label ,callback_data =f"admin_giftcode_pick_{key }",icon_custom_emoji_id =icon ,style =style )
    return InlineKeyboardButton (label ,callback_data =f"admin_giftcode_pick_{key }",style =style )

def admin_giftcode_gift_pick_kb ()->InlineKeyboardMarkup :
    rows =[]
    keys =[k for k ,g in GIFTS .items ()if g .get ("gift_id")]
    i =0
    while i <len (keys ):
        btn_a =_giftcode_pick_button (keys [i ],i )
        if i +1 <len (keys ):
            btn_b =_giftcode_pick_button (keys [i +1 ],i +1 )
            rows .append ([btn_a ,btn_b ])
            i +=2
        else :
            rows .append ([btn_a ])
            i +=1
    rows .append ([InlineKeyboardButton ("برگشت",callback_data ="admin_panel_back",icon_custom_emoji_id ="Paste Here",style ='danger')])
    return InlineKeyboardMarkup (rows )

def ask_gift_username_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton (" برای خودم",callback_data ="gift_username_self",icon_custom_emoji_id ="Paste Here",style ='primary')],
    [InlineKeyboardButton ("برگشت",callback_data ="gift_back_to_list",icon_custom_emoji_id ="Paste Here",style ='danger')],
    ])

def confirm_gift_username_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("بله",callback_data ="gift_confirm_yes",icon_custom_emoji_id ="Paste Here",style ='success'),
    InlineKeyboardButton ("خیر",callback_data ="gift_confirm_no",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ]])

def gift_invoice_kb (hidden :bool ,has_comment :bool ,discount_applied :bool =False )->InlineKeyboardMarkup :
    comment_label ="حذف کامنت"if has_comment else "تنظیم کامنت"
    comment_icon =None if has_comment else "Paste Here"
    comment_cb ="gift_del_comment"if has_comment else "gift_comment_type"

    comment_btn =InlineKeyboardButton (comment_label ,callback_data =comment_cb ,icon_custom_emoji_id =comment_icon ,style ='success')if comment_icon else InlineKeyboardButton (comment_label ,callback_data =comment_cb ,style ='success')

    hide_label ="هاید (فعال)"if hidden else "هاید"
    hide_btn =InlineKeyboardButton (hide_label ,callback_data ="gift_toggle_hide",icon_custom_emoji_id ="Paste Here",style ='success')

    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("تایید",callback_data ="gift_invoice_confirm",icon_custom_emoji_id ="Paste Here",style ='success')],
    [
    InlineKeyboardButton ("کد تخفیف دارم",callback_data ="invoice_enter_discount_code",icon_custom_emoji_id ="Paste Here",style ='primary'),
    InlineKeyboardButton ("کنسل",callback_data ="gift_invoice_cancel",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ],
    [hide_btn ],
    [comment_btn ],
    ])


def gift_comment_type_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("عادی (رایگان)",icon_custom_emoji_id ="Paste Here",callback_data ="gift_comment_free",style ='primary')],
    [InlineKeyboardButton ("برگشت",callback_data ="gift_comment_back_to_invoice",icon_custom_emoji_id ="Paste Here",style ='danger')],
    ])

def gift_comment_input_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("برگشت",callback_data ="gift_comment_input_back",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ]])

def support_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("ارسال تیکت",callback_data ="support_indirect",icon_custom_emoji_id ="Paste Here",style ='primary')],
    [InlineKeyboardButton ("ارتباط مستقیم",url =f"https://t.me/{SUPPORT_USERNAME }",icon_custom_emoji_id ="Paste Here",style ='primary')],
    ])

def support_indirect_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("برگشت",callback_data ="support_back",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ]])

def admin_support_kb (ticket_id :str )->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("پاسخ دادن",icon_custom_emoji_id ="Paste Here",callback_data =f"support_reply_{ticket_id }",style ='primary'),
    ]])

def join_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("عضویت در کانال ریپورت",url =f"https://t.me/{REPORTS_CHANNEL }",icon_custom_emoji_id ="Paste Here",style ='primary')],
    [InlineKeyboardButton ("عضویت در کانال اصلی",url =f"https://t.me/{REQUIRED_CHANNEL }",icon_custom_emoji_id ="Paste Here",style ='primary')],
    [InlineKeyboardButton ("عضو شدم",callback_data ="check_membership",icon_custom_emoji_id ="Paste Here",style ='success')],
    ])

def report_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("حالا اقدام به خرید کن",icon_custom_emoji_id ="Paste Here",url =f"https://t.me/{BOT_USERNAME }",style ='primary'),
    ]])

def track_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("کد پیگیری محصول دارم",callback_data ="track_have_code",icon_custom_emoji_id ="Paste Here",style ='primary'),
    ]])

def track_ask_code_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("برگشت",callback_data ="track_back",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ]])

def invite_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("برگشت",callback_data ="back_to_welcome",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ]])

def affiliate_panel_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("تاریخچه پورسانت‌ها",callback_data ="affiliate_history",icon_custom_emoji_id ="Paste Here",style ='primary')],
    [InlineKeyboardButton ("برگشت",callback_data ="back_to_welcome",icon_custom_emoji_id ="Paste Here",style ='danger')],
    ])

def affiliate_history_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("برگشت",callback_data ="affiliate_panel_back",icon_custom_emoji_id ="Paste Here",style ='danger')],
    ])

def referral_reward_select_kb ()->InlineKeyboardMarkup :
    keyboard =[]
    for k in REFERRAL_REWARD_GIFTS :
        g =GIFTS [k ]
        keyboard .append ([InlineKeyboardButton (f"{g ['emoji']} گیفت {g ['name']}",callback_data =f"referral_reward_{k }",style ='primary')])
    keyboard .append ([InlineKeyboardButton ("برگشت",callback_data ="referral_back",icon_custom_emoji_id ="Paste Here",style ='danger')])
    return InlineKeyboardMarkup (keyboard )

def ask_referral_username_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton (" برای خودم",callback_data ="referral_username_self",icon_custom_emoji_id ="Paste Here",style ='primary')],
    [InlineKeyboardButton ("برگشت",callback_data ="referral_reward_select_back",icon_custom_emoji_id ="Paste Here",style ='danger')],
    ])

def confirm_referral_username_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("بله",icon_custom_emoji_id ="Paste Here",callback_data ="referral_confirm_yes",style ='success'),
    InlineKeyboardButton ("خیر",icon_custom_emoji_id ="Paste Here",callback_data ="referral_confirm_no",style ='danger'),
    ]])

def referral_reward_invoice_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("تایید",callback_data ="referral_invoice_confirm",icon_custom_emoji_id ="Paste Here",style ='success')],
    [InlineKeyboardButton ("کنسل",callback_data ="referral_invoice_cancel",icon_custom_emoji_id ="Paste Here",style ='danger')],
    ])

def admin_panel_kb ()->InlineKeyboardMarkup :
    toggle_label ="خاموش کردن ربات"if BOT_ENABLED else "روشن کردن ربات"
    ref_toggle_label ="غیرفعال‌سازی جایزه دعوت"if REFERRAL_POINTS_ENABLED else "فعال‌سازی جایزه دعوت"


    b_toggle_bot =InlineKeyboardButton (toggle_label ,callback_data ="admin_toggle_bot",icon_custom_emoji_id ="Paste Here",style ='primary')
    b_toggle_ref =InlineKeyboardButton (ref_toggle_label ,callback_data ="admin_toggle_referral_points",icon_custom_emoji_id ="Paste Here",style ='primary')


    b_stats =InlineKeyboardButton ("آمار ربات",callback_data ="admin_stats",icon_custom_emoji_id ="Paste Here",style ='primary')
    b_ranking =InlineKeyboardButton ("رتبه‌بندی موجودی کاربران",callback_data ="admin_balance_ranking",icon_custom_emoji_id ="Paste Here",style ='primary')
    b_tax =InlineKeyboardButton ("گزارش دقیق سفارش‌ها (مالیاتی)",callback_data ="admin_tax_report",icon_custom_emoji_id ="Paste Here",style ='primary')
    b_users =InlineKeyboardButton ("دیدن کاربران ربات",callback_data ="admin_view_users",icon_custom_emoji_id ="Paste Here",style ='primary')
    b_cardtocard =InlineKeyboardButton ("کارت به کارت‌های امروز",callback_data ="admin_daily_cardtocard",icon_custom_emoji_id ="Paste Here",style ='primary')


    b_affiliate =InlineKeyboardButton ("مدیریت سیستم افیلیت",callback_data ="admin_affiliate_menu",icon_custom_emoji_id ="Paste Here",style ='primary')


    b_add_balance =InlineKeyboardButton ("افزایش موجودی کاربر",callback_data ="admin_add_balance",icon_custom_emoji_id ="Paste Here",style ='primary')
    b_sub_balance =InlineKeyboardButton ("کاهش موجودی کاربر",callback_data ="admin_sub_balance",icon_custom_emoji_id ="Paste Here",style ='danger')


    b_block_user =InlineKeyboardButton ("بلاک کاربر",callback_data ="admin_block_user",icon_custom_emoji_id ="Paste Here",style ='danger')
    b_unblock_user =InlineKeyboardButton ("آنبلاک کاربر",callback_data ="admin_unblock_user",icon_custom_emoji_id ="Paste Here",style ='success')


    b_price =InlineKeyboardButton ("تنظیم قیمت",callback_data ="admin_price_menu",icon_custom_emoji_id ="Paste Here",style ='primary')
    b_profit =InlineKeyboardButton ("تغییر درصد سود",callback_data ="admin_profit_menu",icon_custom_emoji_id ="Paste Here",style ='primary')


    b_discount =InlineKeyboardButton ("ساخت کد تخفیف",callback_data ="admin_create_discount",icon_custom_emoji_id ="Paste Here",style ='primary')
    b_giftcode =InlineKeyboardButton ("ساخت کد جایزه مفتکی",icon_custom_emoji_id ="Paste Here",callback_data ="admin_create_giftcode",style ='primary')
    b_deactivate =InlineKeyboardButton ("غیرفعال کردن کد",icon_custom_emoji_id ="Paste Here",callback_data ="admin_deactivate_code",style ='danger')


    b_broadcast =InlineKeyboardButton ("ارسال پیام به تمام کاربران",callback_data ="admin_broadcast",icon_custom_emoji_id ="Paste Here",style ='primary')


    b_reset =InlineKeyboardButton ("ریست کامل داده‌های ربات",callback_data ="admin_reset_confirm",icon_custom_emoji_id ="Paste Here",style ='danger')

    return InlineKeyboardMarkup ([
    [b_toggle_bot ],
    [b_toggle_ref ],
    [b_stats ],
    [b_ranking ],
    [b_tax ],
    [b_users ],
    [b_cardtocard ],
    [b_affiliate ],
    [b_add_balance ],
    [b_sub_balance ],
    [b_block_user ],
    [b_unblock_user ],
    [b_price ],
    [b_profit ],
    [b_discount ],
    [b_giftcode ],
    [b_deactivate ],
    [b_broadcast ],
    [b_reset ],
    ])

def admin_reset_confirm_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("بله، همه چیز پاک بشه",icon_custom_emoji_id ="Paste Here",callback_data ="admin_reset_yes",style ='danger'),
    InlineKeyboardButton ("نه، برگرد",icon_custom_emoji_id ="Paste Here",callback_data ="admin_panel_back",style ='danger'),
    ]])

def admin_back_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("برگشت",callback_data ="admin_panel_back",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ]])


def discount_product_button_label (key :str ,selected :list [str ])->str :
    mark ="[✓]"if key in selected else "[ ]"
    names ={
    "premium":"پرمیوم",
    "stars":"استارز",
    "gift":"گیفت استارز",
    "ton":"تون",
    "giveaway":"گیو‌اوی",
    }
    return f"{mark } {names .get (key ,key )}"


def admin_discount_products_kb (selected =None )->InlineKeyboardMarkup :
    selected =[p for p in (selected or [])if p in DISCOUNT_PRODUCT_ORDER ]
    rows =[
    [
    InlineKeyboardButton (discount_product_button_label ("premium",selected ),callback_data ="admin_discount_product_premium",icon_custom_emoji_id ="Paste Here",style ='primary'),
    InlineKeyboardButton (discount_product_button_label ("stars",selected ),callback_data ="admin_discount_product_stars",icon_custom_emoji_id ="Paste Here",style ='primary'),
    ],
    [
    InlineKeyboardButton (discount_product_button_label ("gift",selected ),callback_data ="admin_discount_product_gift",icon_custom_emoji_id ="Paste Here",style ='primary'),
    InlineKeyboardButton (discount_product_button_label ("ton",selected ),callback_data ="admin_discount_product_ton",icon_custom_emoji_id ="Paste Here",style ='primary'),
    ],
    [
    InlineKeyboardButton (discount_product_button_label ("giveaway",selected ),callback_data ="admin_discount_product_giveaway",icon_custom_emoji_id ="Paste Here",style ='primary'),
    ],
    [
    InlineKeyboardButton ("ثبت کد",callback_data ="admin_discount_products_done",icon_custom_emoji_id ="Paste Here",style ='success'),
    InlineKeyboardButton ("همه محصولات",callback_data ="admin_discount_products_all",icon_custom_emoji_id ="Paste Here",style ='primary'),
    ],
    [InlineKeyboardButton ("برگشت",callback_data ="admin_panel_back",icon_custom_emoji_id ="Paste Here",style ='danger')],
    ]
    return InlineKeyboardMarkup (rows )


def admin_broadcast_ask_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("برگشت",callback_data ="admin_panel_back",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ]])

def admin_broadcast_confirm_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("نه",icon_custom_emoji_id ="Paste Here",callback_data ="admin_broadcast_no",style ='danger'),
    InlineKeyboardButton ("بله",icon_custom_emoji_id ="Paste Here",callback_data ="admin_broadcast_yes",style ='success'),
    ]])

def admin_price_menu_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("استارز تلگرام",icon_custom_emoji_id ="Paste Here",callback_data ="admin_price_stars",style ='primary')],
    [InlineKeyboardButton ("پرمیوم تلگرام",icon_custom_emoji_id ="Paste Here",callback_data ="admin_price_premium",style ='primary')],
    [InlineKeyboardButton ("ارز تون",icon_custom_emoji_id ="Paste Here",callback_data ="admin_price_ton",style ='primary')],
    [InlineKeyboardButton ("گیفت استارز",icon_custom_emoji_id ="Paste Here",callback_data ="admin_price_giftstars",style ='primary')],
    [InlineKeyboardButton ("گیفت NFT",icon_custom_emoji_id ="Paste Here",callback_data ="admin_price_giftnft",style ='primary')],
    [InlineKeyboardButton ("برگشت",callback_data ="admin_panel_back",icon_custom_emoji_id ="Paste Here",style ='danger')],
    ])

def admin_stars_price_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("برگشت",callback_data ="admin_price_menu_back",icon_custom_emoji_id ="Paste Here",style ='danger')],
    ])

def admin_stars_price_ask_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("برگشت",callback_data ="admin_price_stars_back",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ]])

def admin_ton_price_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("برگشت",callback_data ="admin_price_menu_back",icon_custom_emoji_id ="Paste Here",style ='danger')],
    ])

def admin_ton_price_ask_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("برگشت",callback_data ="admin_price_ton_back",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ]])

def admin_premium_price_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("برگشت",callback_data ="admin_price_menu_back",icon_custom_emoji_id ="Paste Here",style ='danger')],
    ])

def admin_premium_plan_select_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [
    InlineKeyboardButton ("3 ماه",callback_data ="admin_premium_plan_3",style ='primary'),
    InlineKeyboardButton ("6 ماه",callback_data ="admin_premium_plan_6",style ='primary'),
    InlineKeyboardButton ("12 ماه",callback_data ="admin_premium_plan_12",style ='primary'),
    ],
    [InlineKeyboardButton ("برگشت",callback_data ="admin_price_premium_back",icon_custom_emoji_id ="Paste Here",style ='danger')],
    ])

def admin_premium_price_ask_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("برگشت",callback_data ="admin_premium_plan_select_back",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ]])

def admin_gift_price_list_kb ()->InlineKeyboardMarkup :
    rows =[]
    keys =list (GIFTS .keys ())
    i =0
    while i <len (keys ):
        g =GIFTS [keys [i ]]
        label_a =f"{g ['emoji']} {g ['name']}"
        if i +1 <len (keys ):
            g2 =GIFTS [keys [i +1 ]]
            label_b =f"{g2 ['emoji']} {g2 ['name']}"
            rows .append ([
            InlineKeyboardButton (label_a ,callback_data =f"admin_gift_price_{keys [i ]}",style ='primary'),
            InlineKeyboardButton (label_b ,callback_data =f"admin_gift_price_{keys [i +1 ]}",style ='primary'),
            ])
            i +=2
        else :
            rows .append ([InlineKeyboardButton (label_a ,callback_data =f"admin_gift_price_{keys [i ]}",style ='primary')])
            i +=1
    rows .append ([InlineKeyboardButton ("برگشت",callback_data ="admin_price_menu_back",icon_custom_emoji_id ="Paste Here",style ='danger')])
    return InlineKeyboardMarkup (rows )

def admin_gift_price_detail_kb (key :str )->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("تغییر قیمت",icon_custom_emoji_id ="Paste Here",callback_data =f"admin_change_gift_price_{key }",style ='primary')],
    [InlineKeyboardButton ("برگشت",callback_data ="admin_gift_price_list_back",icon_custom_emoji_id ="Paste Here",style ='danger')],
    ])

def admin_gift_price_ask_kb (key :str )->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("برگشت",callback_data =f"admin_gift_price_detail_back_{key }",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ]])

def admin_profit_menu_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("استارز تلگرام",icon_custom_emoji_id ="Paste Here",callback_data ="admin_profit_stars",style ='primary')],
    [InlineKeyboardButton ("ارز تون",icon_custom_emoji_id ="Paste Here",callback_data ="admin_profit_ton",style ='primary')],
    [InlineKeyboardButton ("گیفت استارز",icon_custom_emoji_id ="Paste Here",callback_data ="admin_profit_gift",style ='primary')],
    [InlineKeyboardButton ("پرمیوم تلگرام",icon_custom_emoji_id ="Paste Here",callback_data ="admin_profit_premium",style ='primary')],
    [InlineKeyboardButton ("برگشت",callback_data ="admin_panel_back",icon_custom_emoji_id ="Paste Here",style ='danger')],
    ])

def admin_profit_detail_kb (product :str )->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("تنظیم سود",icon_custom_emoji_id ="Paste Here",callback_data =f"admin_set_profit_{product }",style ='primary')],
    [InlineKeyboardButton ("برگشت",callback_data ="admin_profit_menu_back",icon_custom_emoji_id ="Paste Here",style ='danger')],
    ])

def admin_profit_ask_kb (product :str )->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("برگشت",callback_data =f"admin_profit_{product }",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ]])

def admin_affiliate_menu_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([
    [InlineKeyboardButton ("تغییر درصد پورسانت",icon_custom_emoji_id ="Paste Here",callback_data ="admin_affiliate_set_percent",style ='primary')],
    [InlineKeyboardButton ("لیست افیلیت‌ها",icon_custom_emoji_id ="Paste Here",callback_data ="admin_affiliate_list",style ='primary')],
    [InlineKeyboardButton ("برگشت",callback_data ="admin_panel_back",icon_custom_emoji_id ="Paste Here",style ='danger')],
    ])

def admin_affiliate_percent_ask_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("برگشت",callback_data ="admin_affiliate_menu",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ]])

def admin_affiliate_back_kb ()->InlineKeyboardMarkup :
    return InlineKeyboardMarkup ([[
    InlineKeyboardButton ("برگشت",callback_data ="admin_affiliate_menu",icon_custom_emoji_id ="Paste Here",style ='danger'),
    ]])

async def charg_precheckout_handler (update :Update ,context :ContextTypes .DEFAULT_TYPE )->None :
    query =update .pre_checkout_query
    if query .invoice_payload .startswith ("charg_stars:"):
        await query .answer (ok =True )
    else :
        await query .answer (ok =False ,error_message ="خطا در پردازش پرداخت.")

async def charg_successful_payment_handler (update :Update ,context :ContextTypes .DEFAULT_TYPE )->None :
    chat_id =update .effective_chat .id
    payment =update .message .successful_payment
    if not payment .invoice_payload .startswith ("charg_stars:"):
        return
    amount =payment .total_amount
    balance =await get_admin_star_balance (context )
    await update .message .reply_text (
    charg_receipt_text (amount ,balance ),
    parse_mode ="HTML",
    )

async def giftids_command (update :Update ,context :ContextTypes .DEFAULT_TYPE )->None :
    chat_id =update .effective_chat .id
    if chat_id not in ADMIN_CHAT_IDS :
        return
    try :
        gifts =await context .bot .get_available_gifts ()
        if not gifts .gifts :
            await update .message .reply_text ("هیچ گیفتی از تلگرام برنگشت.")
            return
        lines =[f"{custom_emoji ('🎁',"Paste Here")} گیفت‌های واقعی تلگرام (برای پر کردن gift_id):\n"]
        for g in gifts .gifts :
            emoji =getattr (g .sticker ,"emoji",f"{custom_emoji ('❔',"Paste Here")}")if g .sticker else f"{custom_emoji ('❔',"Paste Here")}"
            lines .append (f"{emoji } {custom_emoji ('🆔',"Paste Here")} <code>{g .id }</code> | {custom_emoji ('⭐️',"Paste Here")} {g .star_count }")
        await update .message .reply_text ("\n".join (lines ),parse_mode ="HTML")
    except Exception as e :
        await update .message .reply_text (f"خطا در گرفتن لیست گیفت‌ها: {e }")

async def check_command (update :Update ,context :ContextTypes .DEFAULT_TYPE )->None :
    chat_id =update .effective_chat .id
    if chat_id not in ADMIN_CHAT_IDS :
        return
    context .user_data ["state"]="admin_awaiting_check_code"
    await update .message .reply_text (f"{custom_emoji ('🔢',"Paste Here")} کد پیگیری سفارش رو بگو:",parse_mode ="HTML")

async def gift_send_command (update :Update ,context :ContextTypes .DEFAULT_TYPE )->None :

    chat_id =update .effective_chat .id
    if chat_id not in ADMIN_CHAT_IDS :
        return
    context .user_data ["state"]="admin_awaiting_gift_send_uid"
    context .user_data ["gift_send"]={}
    await update .message .reply_text (f"{custom_emoji ('🆔',"Paste Here")} آیدی عددی کاربر گیرنده گیفت رو بفرست:",parse_mode ="HTML")

async def charg_command (update :Update ,context :ContextTypes .DEFAULT_TYPE )->None :
    chat_id =update .effective_chat .id
    if chat_id not in ADMIN_CHAT_IDS :
        return

    context .user_data ["state"]="admin_awaiting_charg_amount"
    ask_text =f"تعداد استارز رو بگو {custom_emoji ('👀',CHARG_ASK_EMOJI_ID )}"
    await update .message .reply_text (ask_text ,parse_mode ="HTML")

async def start (update :Update ,context :ContextTypes .DEFAULT_TYPE )->None :
    context .user_data .clear ()
    user =update .effective_user
    chat_id =update .effective_chat .id

    if chat_id not in ADMIN_CHAT_IDS and is_user_blocked (user .id ):
        await update .message .reply_text (user_blocked_notice_text (),parse_mode ="HTML",disable_web_page_preview =True )
        return

    if context .args :
        payload =context .args [0 ]
        if payload .startswith ("ref_"):
            try :
                ref_id =int (payload [len ("ref_"):])
                if ref_id !=user .id :
                    PENDING_REFERRALS [user .id ]=ref_id
            except ValueError :
                pass
        elif payload .startswith ("aff_"):
            try :
                aff_id =int (payload [len ("aff_"):])
                if aff_id !=user .id :
                    PENDING_AFFILIATES [user .id ]=aff_id
            except ValueError :
                pass

    if chat_id not in ADMIN_CHAT_IDS :
        if not BOT_ENABLED :
            await update .message .reply_text (BOT_OFF_TEXT ,parse_mode ="HTML")
            return
        if not await is_member (context ,user .id ):
            await update .message .reply_text (JOIN_TEXT ,reply_markup =join_kb (),parse_mode ="HTML")
            return

    is_new_user =user .id not in USERS
    USER_NAMES [user .id ]=user .full_name or (f"@{user .username }"if user .username else "بدون نام")
    if user .username :
        USERNAME_TO_ID ["@"+user .username .lower ()]=user .id
    await register_user_and_referral (user .id ,context )
    await register_affiliate_and_track (user .id ,context )

    await send_random_button_sticker (context ,chat_id )

    if is_new_user :
        await update .message .reply_text (TERMS_TEXT ,reply_markup =terms_confirm_kb (),parse_mode ="HTML")
        return

    await update .message .reply_text (WELCOME_TEXT ,reply_markup =main_kb (chat_id in ADMIN_CHAT_IDS ),parse_mode ="HTML")

async def text_handler (update :Update ,context :ContextTypes .DEFAULT_TYPE )->None :
    text =update .message .text
    menu_text =normalize_menu_text (text )
    user =update .effective_user
    chat_id =update .effective_chat .id
    state =context .user_data .get ("state")

    if chat_id not in ADMIN_CHAT_IDS and is_user_blocked (user .id ):
        await update .message .reply_text (user_blocked_notice_text (),parse_mode ="HTML",disable_web_page_preview =True )
        return



    if chat_id in ADMIN_CHAT_IDS and chat_id in ADMIN_WAITING_SUPPORT_REPLY :
        ticket_id =ADMIN_WAITING_SUPPORT_REPLY .pop (chat_id )
        ticket =SUPPORT_TICKETS .pop (ticket_id ,None )
        if ticket :
            try :
                await context .bot .send_message (
                ticket ["chat_id"],
                f"{SUPPORT_REPLY_HEADER }\n\n{text }",
                reply_to_message_id =ticket ["message_id"],
                parse_mode ="HTML",
                )
            except Exception :
                logging .exception ("خطا در ارسال پاسخ پشتیبانی به کاربر")
        await update .message .reply_text ("پاسخ شما برای کاربر ارسال شد.")
        return


    if chat_id not in ADMIN_CHAT_IDS and not BOT_ENABLED :
        await update .message .reply_text (BOT_OFF_TEXT ,parse_mode ="HTML")
        return


    if chat_id not in ADMIN_CHAT_IDS and not await is_member (context ,user .id ):
        context .user_data .clear ()
        await update .message .reply_text (JOIN_TEXT ,reply_markup =join_kb (),parse_mode ="HTML")
        return

    USER_NAMES [user .id ]=user .full_name or (f"@{user .username }"if user .username else "بدون نام")
    if user .username :
        USERNAME_TO_ID ["@"+user .username .lower ()]=user .id
    await register_user_and_referral (user .id ,context )


    if chat_id in ADMIN_CHAT_IDS :
        if state =="admin_awaiting_addbalance_userid":
            raw =text .strip ()
            if not raw .lstrip ("-").isdigit ():
                await update .message .reply_text ("لطفا فقط آیدی عددی کاربر رو بفرست.")
                return
            context .user_data ["addbalance_uid"]=int (raw )
            context .user_data ["state"]="admin_awaiting_addbalance_amount"
            await update .message .reply_text (
            admin_add_balance_ask_amount_text (int (raw )),reply_markup =admin_add_balance_ask_kb ()
            ,parse_mode ="HTML")
            return

        if state =="admin_awaiting_addbalance_amount":
            raw =text .replace (",","").strip ()
            if not raw .isdigit ()or int (raw )<=0 :
                await update .message .reply_text ("لطفا فقط یه عدد صحیح و بزرگ‌تر از صفر بفرست.")
                return
            amount =int (raw )
            target_uid =context .user_data .get ("addbalance_uid")
            context .user_data ["state"]=None
            context .user_data ["addbalance_uid"]=None
            u =get_user (target_uid )
            u ["balance"]+=amount
            save_data ()
            await update .message .reply_text (
            admin_add_balance_done_text (target_uid ,amount ,u ["balance"])
            ,parse_mode ="HTML")
            try :
                await context .bot .send_message (
                target_uid ,user_balance_gift_text (amount ),parse_mode ="HTML"
                )
            except Exception :
                logging .exception ("خطا در اطلاع‌رسانی افزایش موجودی به کاربر")
            return

        if state =="admin_awaiting_subbalance_userid":
            raw =text .strip ()
            if not raw .lstrip ("-").isdigit ():
                await update .message .reply_text ("لطفا فقط آیدی عددی کاربر رو بفرست.")
                return
            context .user_data ["subbalance_uid"]=int (raw )
            context .user_data ["state"]="admin_awaiting_subbalance_amount"
            await update .message .reply_text (
            admin_sub_balance_ask_amount_text (int (raw )),reply_markup =admin_sub_balance_ask_kb ()
            ,parse_mode ="HTML")
            return

        if state =="admin_awaiting_subbalance_amount":
            raw =text .replace (",","").strip ()
            if not raw .isdigit ()or int (raw )<=0 :
                await update .message .reply_text ("لطفا فقط یه عدد صحیح و بزرگ‌تر از صفر بفرست.")
                return
            amount =int (raw )
            target_uid =context .user_data .get ("subbalance_uid")
            context .user_data ["state"]=None
            context .user_data ["subbalance_amount"]=amount
            u =get_user (target_uid )
            await update .message .reply_text (
            admin_sub_balance_confirm_text (target_uid ,amount ,u ["balance"]),
            reply_markup =admin_sub_balance_confirm_kb (),
            parse_mode ="HTML")
            return

        if state =="admin_awaiting_block_userid":
            raw =text .strip ()
            if not raw .lstrip ("-").isdigit ():
                await update .message .reply_text ("لطفا فقط آیدی عددی کاربر رو بفرست.")
                return
            target_uid =int (raw )
            context .user_data ["state"]=None
            BLOCKED_USERS .add (target_uid )
            save_data ()
            await update .message .reply_text (
            admin_block_user_done_text (target_uid ),reply_markup =admin_back_kb (),parse_mode ="HTML"
            )
            return

        if state =="admin_awaiting_unblock_userid":
            raw =text .strip ()
            if not raw .lstrip ("-").isdigit ():
                await update .message .reply_text ("لطفا فقط آیدی عددی کاربر رو بفرست.")
                return
            target_uid =int (raw )
            context .user_data ["state"]=None
            if target_uid in BLOCKED_USERS :
                BLOCKED_USERS .discard (target_uid )
                save_data ()
                await update .message .reply_text (
                admin_unblock_user_done_text (target_uid ),reply_markup =admin_back_kb (),parse_mode ="HTML"
                )
            else :
                await update .message .reply_text (
                admin_unblock_user_not_blocked_text (target_uid ),reply_markup =admin_back_kb (),parse_mode ="HTML"
                )
            return

        if state =="admin_awaiting_charg_amount":
            raw =text .replace (",","").strip ()
            if not raw .isdigit ()or int (raw )<=0 :
                await update .message .reply_text ("لطفا فقط یه عدد صحیح و بزرگ‌تر از صفر بفرست.")
                return
            amount =int (raw )
            context .user_data ["state"]=None
            await context .bot .send_invoice (
            chat_id =chat_id ,
            title ="افزایش موجودی استارز ربات",
            description =f"شارژ {amount } استارز به موجودی داخلی ربات (برای ارسال خودکار گیفت‌ها)",
            payload =f"charg_stars:{amount }",
            provider_token ="",
            currency ="XTR",
            prices =[LabeledPrice (label ="استارز",amount =amount )],
            )
            return

        if state =="admin_awaiting_broadcast_text":
            context .user_data ["broadcast_text"]=text
            context .user_data ["state"]=None
            await update .message .reply_text (
            broadcast_confirm_text (text ),reply_markup =admin_broadcast_confirm_kb ()
            ,parse_mode ="HTML")
            return

        if state =="admin_awaiting_stars_price":
            raw =text .replace (",","").strip ()
            if not raw .isdigit ():
                await update .message .reply_text (
                "لطفا فقط عدد وارد کن.",reply_markup =admin_stars_price_ask_kb ()
                )
                return
            global STARS_PRICE
            STARS_PRICE =int (raw )
            context .user_data ["state"]=None
            save_data ()
            await update .message .reply_text (
            admin_stars_price_text (),reply_markup =admin_stars_price_kb ()
            ,parse_mode ="HTML")
            return

        if state =="admin_awaiting_ton_price":
            raw =text .replace (",","").strip ()
            if not raw .isdigit ():
                await update .message .reply_text (
                "لطفا فقط عدد وارد کن.",reply_markup =admin_ton_price_ask_kb ()
                )
                return
            global TON_PRICE
            TON_PRICE =round (int (raw )/MIN_TON )
            context .user_data ["state"]=None
            save_data ()
            await update .message .reply_text (
            admin_ton_price_text (),reply_markup =admin_ton_price_kb ()
            ,parse_mode ="HTML")
            return

        if state and state .startswith ("admin_awaiting_premium_price_"):
            plan =state [len ("admin_awaiting_premium_price_"):]
            raw =text .replace (",","").strip ()
            if not raw .isdigit ():
                await update .message .reply_text (
                "لطفا فقط عدد وارد کن.",reply_markup =admin_premium_price_ask_kb ()
                )
                return
            PREMIUM_PRICES [plan ]=int (raw )
            context .user_data ["state"]=None
            save_data ()
            await update .message .reply_text (
            admin_premium_price_text (),reply_markup =admin_premium_price_kb ()
            ,parse_mode ="HTML")
            return

        if state and state .startswith ("admin_awaiting_gift_price_"):
            key =state [len ("admin_awaiting_gift_price_"):]
            raw =text .replace (",","").strip ()
            if not raw .isdigit ():
                await update .message .reply_text (
                "لطفا فقط عدد وارد کن.",reply_markup =admin_gift_price_ask_kb (key )
                )
                return
            GIFTS [key ]["price"]=int (raw )
            context .user_data ["state"]=None
            save_data ()
            await update .message .reply_text (
            admin_gift_price_detail_text (key ),reply_markup =admin_gift_price_detail_kb (key )
            ,parse_mode ="HTML")
            return

        if state =="admin_awaiting_affiliate_percent":
            global AFFILIATE_COMMISSION_PERCENT
            raw =text .replace (",","").replace ("%","").strip ()
            if not raw .replace (".","").isdigit ()or float (raw )<0 :
                await update .message .reply_text (
                "لطفا فقط یک عدد مثبت وارد کن (مثال: 10).",
                reply_markup =admin_affiliate_percent_ask_kb (),
                parse_mode ="HTML")
                return
            AFFILIATE_COMMISSION_PERCENT =round (float (raw ),2 )
            context .user_data ["state"]=None
            save_data ()
            await update .message .reply_text (
            admin_affiliate_percent_set_text (AFFILIATE_COMMISSION_PERCENT ),
            reply_markup =admin_affiliate_menu_kb (),
            parse_mode ="HTML")
            return

        if state and state .startswith ("admin_awaiting_profit_"):
            product =state [len ("admin_awaiting_profit_"):]
            raw =text .replace (",","").replace ("%","").strip ()
            if not raw .replace (".","").isdigit ()or float (raw )<0 :
                await update .message .reply_text (
                "لطفا فقط یک عدد مثبت وارد کن (مثال: 10).",
                reply_markup =admin_profit_ask_kb (product ),
                parse_mode ="HTML")
                return
            PROFIT_PERCENT [product ]=round (float (raw ),2 )
            recalc_prices ()
            context .user_data ["state"]=None
            save_data ()
            text_fn ={
            "stars":admin_profit_stars_text ,
            "ton":admin_profit_ton_text ,
            "gift":admin_profit_gift_text ,
            "premium":admin_profit_premium_text ,
            }.get (product ,admin_profit_stars_text )
            await update .message .reply_text (text_fn (),reply_markup =admin_profit_detail_kb (product ),parse_mode ="HTML")
            return

        if state =="admin_awaiting_discount_code":
            raw_code =text .strip ()
            code_key =raw_code .upper ()
            if not raw_code or " "in raw_code :
                await update .message .reply_text (
                "کد نامعتبره، بدون فاصله یه کد بگو:",reply_markup =admin_back_kb ()
                )
                return
            if code_key in DISCOUNT_CODES :
                await update .message .reply_text (
                "این کد قبلا ساخته شده، یه کد دیگه بگو:",reply_markup =admin_back_kb ()
                )
                return
            context .user_data ["pending_discount"]={"code":code_key ,"display":raw_code ,"products":[]}
            context .user_data ["state"]="admin_awaiting_discount_percent"
            await update .message .reply_text (admin_ask_discount_percent_text (),reply_markup =admin_back_kb (),parse_mode ="HTML")
            return

        if state =="admin_awaiting_discount_percent":
            raw =text .replace ("%","").strip ()
            try :
                percent =float (raw )
            except ValueError :
                percent =-1
            if percent <=0 or percent >100 :
                await update .message .reply_text (
                "لطفا یه عدد بین 1 تا 100 وارد کن.",reply_markup =admin_back_kb ()
                )
                return
            context .user_data ["pending_discount"]["percent"]=percent
            context .user_data ["state"]="admin_awaiting_discount_time"
            await update .message .reply_text (admin_ask_discount_time_text (),reply_markup =admin_back_kb (),parse_mode ="HTML")
            return

        if state =="admin_awaiting_discount_time":
            raw =text .replace (",","").strip ()
            try :
                hours =float (raw )
            except ValueError :
                hours =-1
            if hours <=0 :
                await update .message .reply_text (
                "لطفا یه عدد مثبت وارد کن (به ساعت).",reply_markup =admin_back_kb ()
                )
                return
            context .user_data ["pending_discount"]["hours"]=hours
            context .user_data ["state"]="admin_awaiting_discount_limit"
            await update .message .reply_text (admin_ask_discount_limit_text (),reply_markup =admin_back_kb (),parse_mode ="HTML")
            return

        if state =="admin_awaiting_discount_limit":
            raw =text .replace (",","").strip ()
            if not raw .isdigit ()or int (raw )<=0 :
                await update .message .reply_text (
                "لطفا یه عدد صحیح مثبت وارد کن.",reply_markup =admin_back_kb ()
                )
                return
            limit =int (raw )
            pending =context .user_data .get ("pending_discount",{})
            code_key =pending .get ("code")
            percent =pending .get ("percent")
            hours =pending .get ("hours")
            display =pending .get ("display",code_key )
            if not code_key or percent is None or hours is None :
                context .user_data ["state"]=None
                await update .message .reply_text (
                "یه مشکلی پیش اومد، از اول شروع کن.",reply_markup =admin_back_kb ()
                )
                return
            context .user_data ["pending_discount"]["limit"]=limit
            context .user_data ["state"]="admin_awaiting_discount_products"
            await update .message .reply_text (
            admin_discount_products_prompt_text (context .user_data ["pending_discount"].get ("products",[])),
            reply_markup =admin_discount_products_kb (context .user_data ["pending_discount"].get ("products",[])),
            parse_mode ="HTML",
            )
            return


        if state =="admin_awaiting_discount_products":
            pending =context .user_data .get ("pending_discount")or {}
            selected =[p for p in pending .get ("products",[])if p in DISCOUNT_PRODUCT_ORDER ]
            await update .message .reply_text (
            admin_discount_products_prompt_text (selected ),
            reply_markup =admin_discount_products_kb (selected ),
            parse_mode ="HTML",
            )
            return

        if state =="admin_awaiting_giftcode_code":
            raw_code =text .strip ()
            code_key =raw_code .upper ()
            if not raw_code or " "in raw_code :
                await update .message .reply_text (
                "کد نامعتبره، بدون فاصله یه کد بگو:",reply_markup =admin_back_kb ()
                )
                return
            if code_key in DISCOUNT_CODES or code_key in GIFT_CODES :
                await update .message .reply_text (
                "این کد قبلا استفاده شده، یه کد دیگه بگو:",reply_markup =admin_back_kb ()
                )
                return
            context .user_data ["pending_giftcode"]={"code":code_key }
            context .user_data ["state"]="admin_awaiting_giftcode_limit"
            await update .message .reply_text (admin_ask_giftcode_limit_text (),reply_markup =admin_back_kb ())
            return

        if state =="admin_awaiting_giftcode_limit":
            raw =text .replace (",","").strip ()
            if not raw .isdigit ()or int (raw )<=0 :
                await update .message .reply_text (
                "لطفا یه عدد صحیح مثبت وارد کن.",reply_markup =admin_back_kb ()
                )
                return
            pending =context .user_data .get ("pending_giftcode")or {}
            if not pending .get ("code"):
                context .user_data ["state"]=None
                context .user_data ["pending_giftcode"]=None
                await update .message .reply_text (
                "یه مشکلی پیش اومد، از اول شروع کن.",reply_markup =admin_back_kb ()
                )
                return
            pending ["limit"]=int (raw )
            context .user_data ["pending_giftcode"]=pending
            context .user_data ["state"]="admin_awaiting_giftcode_gift"
            await update .message .reply_text (
            admin_ask_giftcode_gift_text (),reply_markup =admin_giftcode_gift_pick_kb ()
            )
            return

        if state =="admin_awaiting_deactivate_code":
            code_key =text .strip ().upper ()
            if code_key in DISCOUNT_CODES :
                del DISCOUNT_CODES [code_key ]
                context .user_data ["state"]=None
                save_data ()
                await update .message .reply_text (
                admin_code_deactivated_text (code_key ),reply_markup =admin_back_kb ()
                ,parse_mode ="HTML")
                return
            if code_key in GIFT_CODES :
                del GIFT_CODES [code_key ]
                context .user_data ["state"]=None
                save_data ()
                await update .message .reply_text (
                admin_code_deactivated_text (code_key ),reply_markup =admin_back_kb ()
                ,parse_mode ="HTML")
                return
            await update .message .reply_text (
            admin_code_not_found_text (),reply_markup =admin_back_kb ()
            )
            return

        if state =="admin_awaiting_check_code":
            code =text .strip ()
            order =ORDERS .get (code )
            if not order :
                await update .message .reply_text (
                f"{custom_emoji ('❌',"Paste Here")} سفارشی با این کد پیگیری پیدا نشد. یه کد دیگه بفرست یا دوباره /check رو بزن."
                ,parse_mode ="HTML")
                return
            context .user_data ["state"]=None
            await update .message .reply_text (order_status_text (order ),parse_mode ="HTML")
            return

        if state =="admin_awaiting_gift_send_uid":
            raw =text .strip ()
            if not raw .lstrip ("-").isdigit ():
                await update .message .reply_text ("آیدی عددی نامعتبره، فقط عدد بفرست:")
                return
            context .user_data ["gift_send"]={"uid":int (raw )}
            context .user_data ["state"]="admin_awaiting_gift_send_key"
            sendable =[f"• {g ['name']} → <code>{k }</code>"for k ,g in GIFTS .items ()if g .get ("gift_id")]
            await update .message .reply_text (
            f"{custom_emoji ('🎁',"Paste Here")} کلید گیفت رو بفرست (یکی از این‌ها):\n"+"\n".join (sendable ),
            parse_mode ="HTML",
            )
            return

        if state =="admin_awaiting_gift_send_key":
            key =text .strip ()
            gift_info =GIFTS .get (key )
            if not gift_info or not gift_info .get ("gift_id"):
                await update .message .reply_text (
                "این کلید معتبر نیست یا gift_id نداره (یعنی الان قابل ارسال خودکار نیست)، یه کلید دیگه بفرست:"
                )
                return
            pending =context .user_data .get ("gift_send",{})
            pending ["key"]=key
            context .user_data ["gift_send"]=pending
            context .user_data ["state"]="admin_awaiting_gift_send_followup"
            await update .message .reply_text (
            f"{custom_emoji ('✍️',"Paste Here")} متنی که می‌خوای توی یه پیام جدا، بعد از گیفت برای کاربر ارسال بشه رو بفرست.\n"
            "اگه پیامی نمی‌خوای بره، فقط یه خط تیره (-) بفرست."
            ,parse_mode ="HTML")
            return

        if state =="admin_awaiting_gift_send_followup":
            context .user_data ["state"]=None
            pending =context .user_data .get ("gift_send",{})or {}
            target_uid =pending .get ("uid")
            key =pending .get ("key")
            gift_info =GIFTS .get (key ,{})
            gift_id =gift_info .get ("gift_id")
            followup_text =None if text .strip ()=="-"else text .strip ()
            if not target_uid or not gift_id :
                await update .message .reply_text ("یه مشکلی پیش اومد، از /gift دوباره شروع کن.")
                return
            try :
                await context .bot .send_gift (user_id =target_uid ,gift_id =gift_id ,text =followup_text )
            except Exception as e :
                logging .exception ("خطا در ارسال دستی گیفت توسط ادمین")
                await update .message .reply_text (f"{custom_emoji ('⚠️',"Paste Here")} ارسال گیفت با خطا مواجه شد: {e }",parse_mode ="HTML")
                return
            followup_sent =bool (followup_text )
            admin_gift_order_id =new_id ()
            log_order (admin_gift_order_id ,{
            "type":"gift_admin_manual",
            "user_id":target_uid ,
            "key":key ,
            "price":0 ,
            "profit":0 ,
            "status":"done",
            "created_at":persian_now_str (),
            })
            save_data ()
            done_note =" + پیام بعدش ارسال شد."if followup_sent else "."
            await update .message .reply_text (
            f"{custom_emoji ('✅',"Paste Here")} گیفت «{gift_info .get ('name','')}» برای {target_uid } ارسال شد{done_note }"
            ,parse_mode ="HTML")
            return


    if state =="awaiting_username":
        username =text .strip ()
        if not username .startswith ("@"):
            username ="@"+username
        context .user_data .setdefault ("pending_premium",{})["username"]=username
        context .user_data ["state"]=None
        await update .message .reply_text (
        confirm_username_text (username ),reply_markup =confirm_username_kb (),parse_mode ="HTML"
        )
        return

    if state =="awaiting_tonbal_amount":
        raw =text .replace (",","").strip ()
        try :
            amount =float (raw )
        except ValueError :
            await update .message .reply_text ("لطفا فقط عدد رو بفرست. مثال: 1 یا 3")
            return
        if amount <MIN_TON :
            await update .message .reply_text (f"حداقل مقدار سفارش {MIN_TON } TON هست.")
            return
        price =apply_first_purchase_discount (update .effective_user .id ,round (amount *TON_PRICE ))
        context .user_data ["pending_tonbal"]={"amount":amount ,"price":price }
        context .user_data ["state"]="awaiting_tonbal_username"
        await update .message .reply_text (
        TONBAL_ASK_USERNAME_TEXT ,reply_markup =tonbal_username_back_kb (),parse_mode ="HTML"
        )
        return

    if state =="awaiting_tonbal_username":
        username =text .strip ()
        if not username .startswith ("@"):
            username ="@"+username
        context .user_data .setdefault ("pending_tonbal",{})["username"]=username
        context .user_data ["state"]=None
        await update .message .reply_text (
        confirm_username_text (username ),reply_markup =tonbal_confirm_kb (),parse_mode ="HTML"
        )
        return

    if state =="awaiting_topup_amount":
        raw =text .replace (",","").replace (" ","")
        if not raw .isdigit ():
            await update .message .reply_text ("لطفا فقط عدد مبلغ رو بفرست. مثال: 40000")
            return
        amount =int (raw )
        context .user_data ["pending_topup"]={"amount":amount }
        u =get_user (update .effective_user .id )
        if amount >CARD_VERIFICATION_THRESHOLD and not u .get ("card_verified"):
            context .user_data ["state"]="awaiting_card_verification_photo"
            await update .message .reply_text (
            card_verification_prompt_text (amount ),reply_markup =card_verification_prompt_kb (),parse_mode ="HTML"
            )
            return
        context .user_data ["state"]=None
        await update .message .reply_text (
        card_details_text (amount ),reply_markup =card_details_kb (),parse_mode ="HTML"
        )
        return

    if state =="awaiting_crypto_topup_amount":
        raw =text .replace (",","").replace (" ","")
        if not raw .isdigit ():
            await update .message .reply_text ("لطفا فقط عدد مبلغ رو بفرست. مثال: 40000")
            return
        amount =int (raw )
        ton_amount =round (amount /TON_PRICE ,4 )
        memo =f"TOPUP{new_req_id ()}"
        context .user_data ["pending_crypto_topup"]={
        "amount":amount ,
        "ton_amount":ton_amount ,
        "memo":memo ,
        "created_ts":time .time (),
        }
        context .user_data ["state"]=None
        await update .message .reply_text (
        crypto_details_text (amount ,ton_amount ,memo ),reply_markup =crypto_details_kb (),parse_mode ="HTML"
        )
        return

    if state =="awaiting_receipt_photo":
        await update .message .reply_text (f"لطفا رسید پرداخت رو به صورت عکس ارسال کن {custom_emoji ('📷',"Paste Here")}",parse_mode ="HTML")
        return

    if state =="awaiting_stars_amount":
        raw =text .replace (",","").strip ()
        if not raw .isdigit ():
            await update .message .reply_text (
            "لطفا فقط عدد وارد کن. مثال: 100",
            reply_markup =stars_min_error_kb (),
            )
            return
        count =int (raw )
        if count <STARS_MIN :
            await update .message .reply_text (
            STARS_MIN_ERROR_TEXT ,
            reply_markup =stars_min_error_kb (),
            )
            return
        context .user_data ["pending_stars"]={"count":count }
        context .user_data ["state"]="awaiting_stars_username"
        await update .message .reply_text (STARS_ASK_USERNAME_TEXT ,reply_markup =ask_stars_username_kb (),parse_mode ="HTML")
        return

    if state =="awaiting_stars_username":
        username =text .strip ()
        if not username .startswith ("@"):
            username ="@"+username
        context .user_data ["pending_stars"]["username"]=username
        context .user_data ["state"]=None
        await update .message .reply_text (
        confirm_username_text (username ),reply_markup =confirm_stars_username_kb (),parse_mode ="HTML"
        )
        return

    if state =="awaiting_gift_username":
        username =text .strip ()
        if not username .startswith ("@"):
            username ="@"+username
        context .user_data ["pending_gift"]["username"]=username
        context .user_data ["state"]=None
        if username .lower ()not in USERNAME_TO_ID :
            link =f"https://t.me/{BOT_USERNAME }"
            await update .message .reply_text (
            gift_recipient_not_started_text (link ),reply_markup =gift_recipient_not_started_kb (),parse_mode ="HTML"
            )
            return
        await update .message .reply_text (
        confirm_username_text (username ),reply_markup =confirm_gift_username_kb (),parse_mode ="HTML"
        )
        return

    if state =="awaiting_giveaway_channel":
        channel =text .strip ()
        if not channel .startswith ("@")and not channel .lstrip ("-").isdigit ():
            channel ="@"+channel
        g =context .user_data .setdefault ("pending_giveaway",{})
        g ["channel"]=channel
        context .user_data ["state"]=None
        stars =g .get ("stars",0 )
        price =g .get ("price",stars *STARS_PRICE )
        disc =get_user (user .id )["discount_balance"]
        await update .message .reply_text (
        giveaway_invoice_text (stars ,channel ,price ,disc ,price ),
        reply_markup =giveaway_invoice_kb (),
        parse_mode ="HTML",
        )
        return

    if state =="awaiting_gift_comment":
        comment =text .strip ()
        g =context .user_data ["pending_gift"]
        g ["comment"]=comment
        context .user_data ["state"]=None
        key =g ["key"]
        price =g .get ("price",GIFTS [key ]["price"])
        disc =get_user (user .id )["discount_balance"]
        final =compute_final_price (g ,user .id )
        await update .message .reply_text (
        gift_invoice_text (key ,g ["username"],g ["hidden"],comment ,price ,disc ,final ),
        reply_markup =gift_invoice_kb (g ["hidden"],True ,g .get ("discount_applied",False )),
        parse_mode ="HTML",
        )
        return

    if state =="awaiting_referral_username":
        username =text .strip ()
        if not username .startswith ("@"):
            username ="@"+username
        context .user_data ["pending_referral_reward"]["username"]=username
        context .user_data ["state"]=None
        await update .message .reply_text (
        confirm_username_text (username ),reply_markup =confirm_referral_username_kb (),parse_mode ="HTML"
        )
        return

    if state =="awaiting_ton_amount":
        raw =text .replace (",","").strip ()
        try :
            amount =float (raw )
        except ValueError :
            await update .message .reply_text (f"لطفا عدد وارد کن. مثال: 0.5 یا 2")
            return
        if amount <MIN_TON :
            await update .message .reply_text (f"حداقل سفارش {MIN_TON } TON است.")
            return
        context .user_data ["pending_ton"]={"amount":amount }
        context .user_data ["state"]="awaiting_ton_wallet"
        await update .message .reply_text (TON_WALLET_TEXT ,reply_markup =ton_wallet_back_kb (),parse_mode ="HTML")
        return

    if state =="awaiting_ton_wallet":
        wallet =text .strip ()
        if not (wallet .startswith ("UQ")or wallet .startswith ("EQ"))or len (wallet )<40 :
            await update .message .reply_text (
            "آدرس ولت نامعتبر به نظر می‌رسد.\n"
            "آدرس باید با UQ یا EQ شروع شود و کامل باشد."
            )
            return
        context .user_data ["pending_ton"]["wallet"]=wallet
        context .user_data ["state"]=None
        await update .message .reply_text (TON_MEMO_QUESTION_TEXT ,reply_markup =ton_memo_kb (),parse_mode ="HTML")
        return

    if state =="awaiting_ton_memo":
        memo =text .strip ()
        ton =context .user_data ["pending_ton"]
        ton ["memo"]=memo
        ton ["price"]=apply_first_purchase_discount (user .id ,int (ton ["amount"]*TON_PRICE ))
        ton ["discount_applied"]=False
        context .user_data ["state"]=None
        price =ton ["price"]
        disc =get_user (user .id )["discount_balance"]
        await update .message .reply_text (
        ton_invoice_text (ton ["amount"],ton ["wallet"],memo ,price ,disc ,price ),
        reply_markup =ton_invoice_kb (False ),
        parse_mode ="HTML",
        )
        return

    if state =="awaiting_support_message":
        ticket_id =new_req_id ()
        SUPPORT_TICKETS [ticket_id ]={
        "user_id":user .id ,
        "chat_id":chat_id ,
        "message_id":update .message .message_id ,
        }
        await update .message .reply_text (SUPPORT_SENT_CONFIRM_TEXT ,reply_markup =main_kb (chat_id in ADMIN_CHAT_IDS ),parse_mode ="HTML")
        context .user_data ["state"]=None
        for _admin_id in ADMIN_CHAT_IDS :
            try :
                await context .bot .send_message (
                _admin_id ,
                admin_support_text (user ,text ),
                reply_markup =admin_support_kb (ticket_id ),
                parse_mode ="HTML")
            except Exception :
                logging .exception ("خطا در ارسال پیام پشتیبانی به ادمین")
        return

    if state =="awaiting_tracking_code":
        code =text .strip ()
        order =ORDERS .get (code )
        if not order :
            await update .message .reply_text (TRACK_NOT_FOUND_TEXT ,reply_markup =track_ask_code_kb (),parse_mode ="HTML")
            return
        context .user_data ["state"]=None
        await update .message .reply_text (order_status_text (order ),parse_mode ="HTML")
        return


    if menu_text =="ثبت سفارش":
        await send_random_button_sticker (context ,chat_id )
        await update .message .reply_text (PRODUCT_TEXT ,reply_markup =product_kb (),parse_mode ="HTML")
        return

    if menu_text =="شارژ حساب":
        await send_random_button_sticker (context ,chat_id )
        balance =get_user (user .id )["balance"]
        await update .message .reply_text (wallet_text (balance ),reply_markup =wallet_kb (),parse_mode ="HTML")
        return

    if menu_text =="حساب کاربری":
        await send_random_button_sticker (context ,chat_id )
        await update .message .reply_text (account_text (user ),reply_markup =account_kb (),parse_mode ="HTML")
        return

    if menu_text =="زیر مجموعه گیری":
        await send_random_button_sticker (context ,chat_id )
        await update .message .reply_text (referral_text (user ),reply_markup =invite_kb (),parse_mode ="HTML")
        return

    if menu_text =="افیلیت":
        await send_random_button_sticker (context ,chat_id )
        await update .message .reply_text (affiliate_panel_text (user ),reply_markup =affiliate_panel_kb (),parse_mode ="HTML",disable_web_page_preview =True )
        return

    if menu_text =="پشتیبانی":
        await send_random_button_sticker (context ,chat_id )
        await update .message .reply_text (SUPPORT_TEXT ,reply_markup =support_kb (),parse_mode ="HTML")
        return

    if menu_text =="پیگیری سفارش":
        await send_random_button_sticker (context ,chat_id )
        await update .message .reply_text (TRACK_TEXT ,reply_markup =track_kb (),parse_mode ="HTML")
        return

    if menu_text =="پنل ادمین"and chat_id in ADMIN_CHAT_IDS :
        await send_random_button_sticker (context ,chat_id )
        await update .message .reply_text (admin_panel_text (),reply_markup =admin_panel_kb (),parse_mode ="HTML")
        return

    if state =="awaiting_invoice_discount_code":
        context .user_data ["state"]=None
        applied =await apply_discount_code_to_current_invoice (update ,context ,user ,text )
        if not applied :
            await update .message .reply_text (
            f"{custom_emoji ('🥇',"Paste Here")} کد تخفیف را فقط وقتی بفرست که فاکتور سفارش باز است.",
            parse_mode ="HTML",
            do_quote =True ,
            )
        return


    possible_code =text .strip ().upper ()
    if possible_code and " "not in possible_code and possible_code in GIFT_CODES :
        entry =GIFT_CODES [possible_code ]
        if user .id in entry .get ("used_by",[]):
            await update .message .reply_text (giftcode_already_used_text (),parse_mode ="HTML",do_quote =True )
            return
        if "limit"in entry and entry .get ("used_count",0 )>=entry ["limit"]:
            await update .message .reply_text (giftcode_limit_reached_text (),parse_mode ="HTML",do_quote =True )
            return
        gift_key =entry .get ("gift_key")
        gift_info =GIFTS .get (gift_key ,{})
        gift_id =gift_info .get ("gift_id")
        if not gift_id :
            await update .message .reply_text (
            f"{custom_emoji ('⚠️',"Paste Here")} این کد جایزه فعلا قابل ارسال نیست، به پشتیبانی خبر بده.",do_quote =True
            ,parse_mode ="HTML")
            return
        try :
            await context .bot .send_gift (user_id =user .id ,gift_id =gift_id )
        except Exception :
            logging .exception ("خطا در ارسال خودکار گیفت کد جایزه مفتکی")
            await update .message .reply_text (
            f"{custom_emoji ('⚠️',"Paste Here")} مشکلی توی ارسال گیفت پیش اومد، دوباره امتحان کن یا با پشتیبانی در ارتباط باش.",
            do_quote =True ,
            parse_mode ="HTML")
            return
        entry .setdefault ("used_by",[]).append (user .id )
        entry ["used_count"]=entry .get ("used_count",0 )+1
        gcode_order_id =new_id ()
        gift_price =gift_info .get ("price",0 )
        gcode_profit =0
        if PROFIT_PERCENT .get ("gift"):
            gcode_profit =-round (gift_price /(1 +PROFIT_PERCENT ["gift"]/100 ))
        log_order (gcode_order_id ,{
        "type":"gift_code",
        "chat_id":chat_id ,
        "user_id":user .id ,
        "buyer_name":user .full_name ,
        "key":gift_key ,
        "username":f"@{user .username }"if user .username else str (user .id ),
        "code":possible_code ,
        "price":0 ,
        "profit":gcode_profit ,
        "status":"done",
        "created_at":persian_now_str (),
        })
        save_data ()
        await update .message .reply_text (giftcode_success_text (gift_key ),parse_mode ="HTML",do_quote =True )
        return

    reply =MAIN_PLACEHOLDER .get (text )
    if reply :
        await update .message .reply_text (reply )

async def photo_handler (update :Update ,context :ContextTypes .DEFAULT_TYPE )->None :
    chat_id =update .effective_chat .id
    if chat_id not in ADMIN_CHAT_IDS and is_user_blocked (update .effective_user .id ):
        await update .message .reply_text (user_blocked_notice_text (),parse_mode ="HTML",disable_web_page_preview =True )
        return
    state =context .user_data .get ("state")
    if state =="awaiting_card_verification_photo":
        user =update .effective_user
        pending =context .user_data .get ("pending_topup")
        if not pending :
            await update .message .reply_text ("درخواست شارژ پیدا نشد، لطفا دوباره شروع کن.")
            context .user_data ["state"]=None
            return

        amount =pending ["amount"]
        req_id =new_req_id ()
        CARD_VERIFICATION_REQUESTS [req_id ]={
        "user_id":user .id ,
        "chat_id":update .effective_chat .id ,
        "amount":amount ,
        }

        for _admin_id in ADMIN_CHAT_IDS :
            try :
                await context .bot .send_photo (
                _admin_id ,
                update .message .photo [-1 ].file_id ,
                caption =admin_card_verification_caption (user ,amount ,req_id ),
                reply_markup =admin_card_verification_kb (req_id ),
                parse_mode ="HTML")
            except Exception :
                logging .exception ("خطا در ارسال عکس احراز کارت به ادمین")

        try :
            group_msg =await context .bot .send_photo (
            ORDERS_GROUP_ID ,
            update .message .photo [-1 ].file_id ,
            caption =admin_card_verification_caption (user ,amount ,req_id ),
            reply_markup =admin_card_verification_kb (req_id ),
            parse_mode ="HTML")
            CARD_VERIFICATION_REQUESTS [req_id ]["group_msg"]={
            "chat_id":ORDERS_GROUP_ID ,
            "message_id":group_msg .message_id ,
            }
        except Exception :
            logging .exception ("خطا در ارسال عکس احراز کارت به گروه")

        save_data ()
        context .user_data ["state"]=None
        await update .message .reply_text (
        f"{custom_emoji ('⏳',"Paste Here")} عکس دریافت شد و برای بررسی ارسال شد. بعد از تایید پشتیبانی خودکار ادامه می‌دی.",
        parse_mode ="HTML",
        )
        return

    if state !="awaiting_receipt_photo":
        return
    user =update .effective_user
    pending =context .user_data .get ("pending_topup")
    if not pending :
        await update .message .reply_text ("درخواست شارژ پیدا نشد، لطفا دوباره شروع کن.")
        context .user_data ["state"]=None
        return

    amount =pending ["amount"]
    req_id =new_req_id ()
    TOPUP_REQUESTS [req_id ]={
    "user_id":user .id ,
    "chat_id":update .effective_chat .id ,
    "amount":amount ,
    }

    for _admin_id in ADMIN_CHAT_IDS :
        try :
            await context .bot .send_photo (
            _admin_id ,
            update .message .photo [-1 ].file_id ,
            caption =admin_topup_caption (user ,amount ,req_id ),
            reply_markup =admin_topup_kb (req_id ),
            parse_mode ="HTML")
        except Exception :
            logging .exception ("خطا در ارسال رسید به ادمین")

    try :
        group_msg =await context .bot .send_photo (
        ORDERS_GROUP_ID ,
        update .message .photo [-1 ].file_id ,
        caption =admin_topup_caption (user ,amount ,req_id ),
        reply_markup =admin_topup_kb (req_id ),
        parse_mode ="HTML")
        TOPUP_REQUESTS [req_id ]["group_msg"]={
        "chat_id":ORDERS_GROUP_ID ,
        "message_id":group_msg .message_id ,
        }
        try :
            await context .bot .pin_chat_message (
            chat_id =ORDERS_GROUP_ID ,message_id =group_msg .message_id ,disable_notification =True
            )
        except Exception :
            logging .exception ("خطا در پین کردن رسید توی گروه")
    except Exception :
        logging .exception ("خطا در ارسال رسید به گروه")

    context .user_data ["state"]=None
    context .user_data ["pending_topup"]=None
    await update .message .reply_text (RECEIPT_SENT_TEXT ,parse_mode ="HTML")

async def callback_router (update :Update ,context :ContextTypes .DEFAULT_TYPE )->None :
    global BOT_ENABLED
    global REFERRAL_POINTS_ENABLED
    query =update .callback_query
    data =query .data
    user =update .effective_user
    chat_id =update .effective_chat .id
    await query .answer ()

    if chat_id not in ADMIN_CHAT_IDS and is_user_blocked (user .id ):
        await context .bot .send_message (chat_id ,user_blocked_notice_text (),parse_mode ="HTML",disable_web_page_preview =True )
        return


    if data =="terms_confirmed":
        USER_NAMES [user .id ]=user .full_name or (f"@{user .username }"if user .username else "بدون نام")
        if user .username :
            USERNAME_TO_ID ["@"+user .username .lower ()]=user .id
        await register_user_and_referral (user .id ,context )
        await query .edit_message_reply_markup (reply_markup =None )
        await context .bot .send_message (chat_id ,WELCOME_TEXT ,reply_markup =main_kb (chat_id in ADMIN_CHAT_IDS ),parse_mode ="HTML")
        return

    if data in ("enter_discount_code","invoice_enter_discount_code"):
        storage_key ,product_key ,payload =get_pending_invoice_payload (context )
        if not payload :
            await query .answer ("اول فاکتور سفارش را بساز.",show_alert =True )
            return
        context .user_data ["state"]="awaiting_invoice_discount_code"
        set_active_pending_invoice (context ,product_key )
        context .user_data ["pending_invoice_ref"]={
        "chat_id":chat_id ,
        "message_id":query .message .message_id ,
        }
        await query .edit_message_text (
        f"{custom_emoji ('🎟',"Paste Here")} کد تخفیف را بفرست تا همین سفارش بررسی شود {custom_emoji ('👇',"Paste Here")}",
        reply_markup =InlineKeyboardMarkup ([
        [InlineKeyboardButton ("برگشت",callback_data ="invoice_discount_back",icon_custom_emoji_id ="Paste Here",style ='danger')],
        ]),
        parse_mode ="HTML",
        )
        return

    if data =="check_membership":
        if await is_member (context ,user .id ):
            USER_NAMES [user .id ]=user .full_name or (f"@{user .username }"if user .username else "بدون نام")
            if user .username :
                USERNAME_TO_ID ["@"+user .username .lower ()]=user .id
            await register_user_and_referral (user .id ,context )
            await query .edit_message_text (JOIN_CONFIRMED_TEXT ,parse_mode ="HTML")
            await context .bot .send_message (chat_id ,WELCOME_TEXT ,reply_markup =main_kb (chat_id in ADMIN_CHAT_IDS ),parse_mode ="HTML")
        else :
            await query .answer (
            "هنوز در کانال عضو نشدید! لطفا ابتدا عضو شوید سپس دوباره امتحان کنید.",
            show_alert =True ,
            )
        return

    if chat_id not in ADMIN_CHAT_IDS :
        if not BOT_ENABLED :
            await query .answer (BOT_OFF_TEXT ,show_alert =True )
            return
        if not await is_member (context ,user .id ):
            context .user_data .clear ()
            await query .edit_message_text (JOIN_TEXT ,reply_markup =join_kb (),parse_mode ="HTML")
            return

    if data =="account_analyze":
        await query .edit_message_text (account_analyze_text (user ),reply_markup =account_analyze_kb (),parse_mode ="HTML")
        return

    if data =="account_back":
        await query .edit_message_text (account_text (user ),reply_markup =account_kb (),parse_mode ="HTML")
        return

    USER_NAMES [user .id ]=user .full_name or (f"@{user .username }"if user .username else "بدون نام")
    if user .username :
        USERNAME_TO_ID ["@"+user .username .lower ()]=user .id
    await register_user_and_referral (user .id ,context )
    await register_affiliate_and_track (user .id ,context )

    if data .startswith ("admin_")and chat_id not in ADMIN_CHAT_IDS :
        return


    if data =="back_to_welcome":
        context .user_data .clear ()
        await query .edit_message_text (WELCOME_TEXT ,parse_mode ="HTML")
        return

    if data =="affiliate_history":
        await query .edit_message_text (affiliate_history_text (user ),reply_markup =affiliate_history_kb (),parse_mode ="HTML")
        return

    if data =="affiliate_panel_back":
        await query .edit_message_text (affiliate_panel_text (user ),reply_markup =affiliate_panel_kb (),parse_mode ="HTML",disable_web_page_preview =True )
        return

    if data =="back_to_products":
        context .user_data ["state"]=None
        await query .edit_message_text (PRODUCT_TEXT ,reply_markup =product_kb (),parse_mode ="HTML")
        return

    if data =="invoice_discount_back":
        context .user_data ["state"]=None
        await edit_current_invoice_message (context ,user .id )
        return



    if data =="product_gift_stars":
        await query .edit_message_text (GIFT_LIST_TEXT ,reply_markup =gift_list_kb (),parse_mode ="HTML")
        return

    if data =="gift_back_to_list":
        context .user_data ["state"]=None
        await query .edit_message_text (GIFT_LIST_TEXT ,reply_markup =gift_list_kb (),parse_mode ="HTML")
        return

    if data =="gift_recheck_start":
        pending =context .user_data .get ("pending_gift")
        if not pending or not pending .get ("username"):
            await query .answer ("سفارش پیدا نشد، از اول امتحان کن.",show_alert =True )
            return
        username =pending ["username"]
        if username .lower ()not in USERNAME_TO_ID :
            await query .answer ("هنوز استارت نکرده! صبر کن گیرنده رو دکمه استارت بزنه، بعد دوباره امتحان کن.",show_alert =True )
            return
        await query .edit_message_text (
        confirm_username_text (username ),reply_markup =confirm_gift_username_kb (),parse_mode ="HTML"
        )
        return

    if data .startswith ("gift_select_"):
        key =data [len ("gift_select_"):]
        if key not in GIFTS :
            return
        if not GIFTS [key ].get ("gift_id"):
            await query .answer (f"🚫 این گیفت فعلاً ناموجود است، لطفاً گیفت دیگه‌ای رو انتخاب کن.",show_alert =True )
            return

        if key in SELF_ONLY_GIFTS :


            if not user .username :
                await query .edit_message_text (
                "برای این گیفت باید یوزرنیم تلگرام داشته باشی (چون فقط برای خودت ارسال می‌شه).\n"
                "از تنظیمات تلگرام یه یوزرنیم بذار و دوباره امتحان کن.",
                reply_markup =InlineKeyboardMarkup ([[
                InlineKeyboardButton ("برگشت",callback_data ="gift_back_to_list",icon_custom_emoji_id ="Paste Here",style ='danger'),
                ]]),
                )
                return
            username ="@"+user .username
            price =apply_first_purchase_discount (user .id ,GIFTS [key ]["price"])
            context .user_data ["pending_gift"]={
            "key":key ,
            "username":username ,
            "hidden":False ,
            "comment":None ,
            "price":price ,
            "discount_applied":False ,
            }
            context .user_data ["state"]=None
            disc =get_user (user .id )["discount_balance"]
            await query .edit_message_text (
            gift_invoice_text (key ,username ,False ,None ,price ,disc ,price ),
            reply_markup =gift_invoice_kb (False ,False ,False ),
            parse_mode ="HTML",
            )
            return

        context .user_data ["pending_gift"]={
        "key":key ,
        "username":None ,
        "hidden":False ,
        "comment":None ,
        }
        context .user_data ["state"]="awaiting_gift_username"
        await query .edit_message_text (GIFT_ASK_USERNAME_TEXT ,reply_markup =ask_gift_username_kb (),parse_mode ="HTML")
        return

    if data =="gift_username_self":
        if user .username :
            username ="@"+user .username
            context .user_data ["pending_gift"]["username"]=username
            context .user_data ["state"]=None
            await query .edit_message_text (
            confirm_username_text (username ),reply_markup =confirm_gift_username_kb (),parse_mode ="HTML"
            )
        else :
            context .user_data ["state"]="awaiting_gift_username"
            await query .edit_message_text (
            "شما در تلگرام یوزرنیم ندارید.\n"
            "لطفا یوزرنیم شخص مورد نظر را با @ ارسال کنید.",
            reply_markup =InlineKeyboardMarkup ([[
            InlineKeyboardButton ("برگشت",callback_data ="gift_back_to_list",icon_custom_emoji_id ="Paste Here",style ='danger'),
            ]]),
            )
        return

    if data =="gift_confirm_no":
        context .user_data ["state"]="awaiting_gift_username"
        await query .edit_message_text (GIFT_ASK_USERNAME_TEXT ,reply_markup =ask_gift_username_kb (),parse_mode ="HTML")
        return

    if data =="gift_confirm_yes":
        g =context .user_data .get ("pending_gift",{})
        key =g .get ("key","")
        username =g .get ("username","-")
        g ["price"]=apply_first_purchase_discount (user .id ,GIFTS [key ]["price"])
        g ["discount_applied"]=False
        price =g ["price"]
        disc =get_user (user .id )["discount_balance"]
        await query .edit_message_text (
        gift_invoice_text (key ,username ,False ,None ,price ,disc ,price ),
        reply_markup =gift_invoice_kb (False ,False ,False ),
        parse_mode ="HTML",
        )
        return

    if data =="gift_toggle_hide":
        await query .answer (
        "این قابلیت توسط تلگرام برای بات‌ها پشتیبانی نمی‌شه و روی ارسال خودکار اثر نداره؛ "
        "فقط برای اطلاع ادمین ثبت می‌شه که موقع ارسال دستی رعایتش کنه.",
        show_alert =True ,
        )
        g =context .user_data .get ("pending_gift",{})
        g ["hidden"]=not g .get ("hidden",True )
        key =g ["key"]
        username =g ["username"]
        comment =g .get ("comment")
        price =g .get ("price",GIFTS [key ]["price"])
        disc =get_user (user .id )["discount_balance"]
        final =compute_final_price (g ,user .id )
        await query .edit_message_text (
        gift_invoice_text (key ,username ,g ["hidden"],comment ,price ,disc ,final ),
        reply_markup =gift_invoice_kb (g ["hidden"],bool (comment ),g .get ("discount_applied",False )),
        parse_mode ="HTML",
        )
        return

    if data =="gift_comment_type":
        await query .edit_message_text (
        GIFT_COMMENT_TYPE_TEXT ,reply_markup =gift_comment_type_kb (),parse_mode ="HTML"
        )
        return

    if data =="gift_comment_back_to_invoice":
        g =context .user_data .get ("pending_gift",{})
        key =g ["key"]
        username =g ["username"]
        comment =g .get ("comment")
        price =g .get ("price",GIFTS [key ]["price"])
        disc =get_user (user .id )["discount_balance"]
        final =compute_final_price (g ,user .id )
        await query .edit_message_text (
        gift_invoice_text (key ,username ,g ["hidden"],comment ,price ,disc ,final ),
        reply_markup =gift_invoice_kb (g ["hidden"],bool (comment ),g .get ("discount_applied",False )),
        parse_mode ="HTML",
        )
        return

    if data =="gift_comment_free":
        context .user_data ["state"]="awaiting_gift_comment"
        await query .edit_message_text (
        GIFT_COMMENT_INPUT_TEXT ,reply_markup =gift_comment_input_kb (),parse_mode ="HTML"
        )
        return

    if data =="gift_comment_input_back":
        context .user_data ["state"]=None
        await query .edit_message_text (
        GIFT_COMMENT_TYPE_TEXT ,reply_markup =gift_comment_type_kb (),parse_mode ="HTML"
        )
        return

    if data =="gift_del_comment":
        g =context .user_data .get ("pending_gift",{})
        g ["comment"]=None
        key =g ["key"]
        username =g ["username"]
        price =g .get ("price",GIFTS [key ]["price"])
        disc =get_user (user .id )["discount_balance"]
        final =compute_final_price (g ,user .id )
        await query .edit_message_text (
        gift_invoice_text (key ,username ,g ["hidden"],None ,price ,disc ,final ),
        reply_markup =gift_invoice_kb (g ["hidden"],False ,g .get ("discount_applied",False )),
        parse_mode ="HTML",
        )
        return

    if data =="gift_invoice_discount":
        g =context .user_data .get ("pending_gift",{})
        g ["discount_applied"]=not g .get ("discount_applied",False )
        key =g ["key"]
        username =g ["username"]
        comment =g .get ("comment")
        price =g .get ("price",GIFTS [key ]["price"])
        disc =get_user (user .id )["discount_balance"]
        final =compute_final_price (g ,user .id )
        await query .edit_message_text (
        gift_invoice_text (key ,username ,g ["hidden"],comment ,price ,disc ,final ),
        reply_markup =gift_invoice_kb (g ["hidden"],bool (comment ),g ["discount_applied"]),
        parse_mode ="HTML",
        )
        return

    if data =="gift_invoice_cancel":
        context .user_data ["pending_gift"]=None
        clear_active_pending_invoice (context )
        context .user_data ["state"]=None
        await query .edit_message_text (CANCELLED_TEXT ,parse_mode ="HTML")
        return

    if data =="gift_invoice_confirm":
        g =context .user_data .get ("pending_gift",{})
        key =g .get ("key","")
        username =g .get ("username","-")
        hidden =g .get ("hidden",True )
        comment =g .get ("comment")
        price =g .get ("price",GIFTS [key ]["price"])
        final =compute_final_price (g ,user .id )
        u =get_user (user .id )
        if u ["balance"]>=final :
            u ["balance"]-=final
            consume_discount_if_applied (g ,user .id )
            consume_discount_code_if_active (user .id )
            apply_referral_commission (user .id ,final )
            order_id =new_id ()
            u ["orders"].append (
            f"{custom_emoji ('🎁',"Paste Here")} خرید {gift_label (key )} - به مبلغ {fmt (final )} تومان"
            )
            u ["orders"]=u ["orders"][-50 :]
            context .user_data ["pending_gift"]=None
            clear_active_pending_invoice (context )
            ORDERS [order_id ]={
            "type":"gift",
            "chat_id":update .effective_chat .id ,
            "user_id":user .id ,
            "buyer_name":user .full_name ,
            "key":key ,
            "username":username ,
            "hidden":hidden ,
            "comment":comment ,
            "price":final ,
            "profit":order_profit_amount ("gift",final ),
            "status":"pending",
            "created_at":persian_now_str (),
            }
            log_order (order_id ,ORDERS [order_id ])
            save_data ()




            auto_ok ,status_note =await auto_send_gift_order (context ,ORDERS [order_id ])
            if auto_ok :
                ORDERS [order_id ]["status"]="done"
                mark_order_log_done (order_id )
                save_data ()
                await query .edit_message_text (
                gift_done_text (key ,username ,final ,order_id ),parse_mode ="HTML"
                )
                await send_report_to_channel (context ,ORDERS [order_id ])
                await notify_admins_and_group (
                context ,
                admin_gift_text (user ,key ,username ,hidden ,comment ,final ,order_id )
                +f"\n\n{custom_emoji ('🤖',"Paste Here")} خودکار ارسال شد (بدون نیاز به تایید).",
                parse_mode ="HTML",
                order_id =order_id ,
                )
            else :
                await query .edit_message_text (gift_success_text (key ,username ,final ,order_id ),parse_mode ="HTML")
                await notify_admins_and_group (
                context ,
                admin_gift_text (user ,key ,username ,hidden ,comment ,final ,order_id )+status_note ,
                reply_markup =admin_order_kb (order_id ),
                parse_mode ="HTML",
                order_id =order_id ,
                )
        else :
            shortfall =final -u ["balance"]
            context .user_data ["topup_origin"]="invoice"
            context .user_data ["last_invoice_shortfall_price"]=final
            await query .edit_message_text (insufficient_text (shortfall ),reply_markup =insufficient_kb (),parse_mode ="HTML")
        return


    if data =="product_premium":
        await query .edit_message_text (PREMIUM_TEXT ,reply_markup =premium_kb (),parse_mode ="HTML")
        return

    if data in ("premium_3","premium_6","premium_12"):
        plan =data .split ("_")[1 ]
        context .user_data ["pending_premium"]={
        "plan":plan ,
        "price":apply_first_purchase_discount (user .id ,PREMIUM_PRICES [plan ]),
        }
        context .user_data ["state"]="awaiting_username"
        await query .edit_message_text (GIFT_ASK_USERNAME_TEXT ,reply_markup =ask_username_kb (),parse_mode ="HTML")
        return

    if data =="back_to_premium":
        context .user_data ["state"]=None
        await query .edit_message_text (PREMIUM_TEXT ,reply_markup =premium_kb (),parse_mode ="HTML")
        return

    if data =="username_self":
        if user .username :
            username ="@"+user .username
            context .user_data .setdefault ("pending_premium",{})["username"]=username
            context .user_data ["state"]=None
            await query .edit_message_text (
            confirm_username_text (username ),reply_markup =confirm_username_kb (),parse_mode ="HTML"
            )
        else :
            context .user_data ["state"]="awaiting_username"
            await query .edit_message_text (
            "شما در تلگرام یوزرنیم ندارید.\n"
            "لطفا یوزرنیم شخص مورد نظر را با @ ارسال کنید.",
            reply_markup =InlineKeyboardMarkup ([[
            InlineKeyboardButton ("برگشت",callback_data ="back_to_ask_username",icon_custom_emoji_id ="Paste Here",style ='danger'),
            ]]),
            )
        return

    if data =="back_to_ask_username":
        context .user_data ["state"]="awaiting_username"
        await query .edit_message_text (GIFT_ASK_USERNAME_TEXT ,reply_markup =ask_username_kb (),parse_mode ="HTML")
        return

    if data =="confirm_no":
        context .user_data ["state"]="awaiting_username"
        await query .edit_message_text (GIFT_ASK_USERNAME_TEXT ,reply_markup =ask_username_kb (),parse_mode ="HTML")
        return

    if data =="confirm_yes":
        order =context .user_data .get ("pending_premium",{})
        order ["discount_applied"]=False
        plan =order .get ("plan","?")
        price =order .get ("price",0 )
        username =order .get ("username","-")
        disc =get_user (user .id )["discount_balance"]
        await query .edit_message_text (
        premium_invoice_text (plan ,price ,username ,disc ,price ),
        reply_markup =invoice_kb (False ),
        parse_mode ="HTML",
        )
        return

    if data =="invoice_discount":
        order =context .user_data .get ("pending_premium",{})
        order ["discount_applied"]=not order .get ("discount_applied",False )
        plan =order .get ("plan","?")
        price =order .get ("price",0 )
        username =order .get ("username","-")
        disc =get_user (user .id )["discount_balance"]
        final =compute_final_price (order ,user .id )
        await query .edit_message_text (
        premium_invoice_text (plan ,price ,username ,disc ,final ),
        reply_markup =invoice_kb (order ["discount_applied"]),
        parse_mode ="HTML",
        )
        return

    if data =="invoice_cancel":
        context .user_data ["pending_premium"]=None
        clear_active_pending_invoice (context )
        context .user_data ["state"]=None
        await query .edit_message_text (CANCELLED_TEXT ,parse_mode ="HTML")
        return

    if data =="invoice_confirm":
        order =context .user_data .get ("pending_premium",{})
        plan =order .get ("plan","?")
        price =order .get ("price",0 )
        username =order .get ("username","-")
        if plan =="?"or username =="-":
            await query .answer ("این سفارش قبلاً پردازش شده یا نامعتبره.",show_alert =True )
            return
        final =compute_final_price (order ,user .id )
        u =get_user (user .id )
        if u ["balance"]>=final :
            u ["balance"]-=final
            consume_discount_if_applied (order ,user .id )
            consume_discount_code_if_active (user .id )
            apply_referral_commission (user .id ,final )
            order_id =new_id ()
            u ["orders"].append (
            f"{custom_emoji ('💎',"Paste Here")} پرمیوم {plan } ماهه - به مبلغ {fmt (final )} تومان"
            )
            u ["orders"]=u ["orders"][-50 :]
            context .user_data ["pending_premium"]=None

            ORDERS [order_id ]={
            "type":"premium",
            "chat_id":update .effective_chat .id ,
            "user_id":user .id ,
            "buyer_name":user .full_name ,
            "plan":plan ,
            "username":username ,
            "price":final ,
            "profit":order_profit_amount ("premium",final ),
            "status":"pending",
            "created_at":persian_now_str (),
            }
            log_order (order_id ,ORDERS [order_id ])
            save_data ()



            auto_ok ,auto_err ,confirm_links =await buy_premium_market (username ,int (plan ))
            if auto_ok :
                ORDERS [order_id ]["status"]="done"
                mark_order_log_done (order_id )
                save_data ()
                await query .edit_message_text (
                premium_done_text (plan ,username ,final ,order_id ),parse_mode ="HTML"
                )
                await send_report_to_channel (context ,ORDERS [order_id ])
                await notify_admins_and_group (
                context ,
                admin_premium_text (user ,plan ,username ,final ,order_id )
                +f"\n\n{custom_emoji ('🤖',"Paste Here")} خودکار خریداری و ارسال شد (بدون نیاز به تایید).",
                parse_mode ="HTML",
                order_id =order_id ,
                )
            else :
                await query .edit_message_text (premium_success_text (plan ,username ,final ,order_id ),parse_mode ="HTML")
                if confirm_links :
                    ORDERS [order_id ]["confirm_links"]=confirm_links
                    order_kb =pending_link_kb (order_id )
                    note =(
                    f"\n\n{custom_emoji ('🔒',"Paste Here")} لینک تراکنش مخفیه. فقط وقتی روی «نمایش لینک تراکنش» "
                    "بزنی، لینک واقعی برات باز می‌شه و روی پیام می‌نویسه تایید شده توسط تو، تا بقیه دوباره نزنن و تراکنش دوبار پردازش نشه."
                    )
                else :
                    order_kb =admin_order_kb (order_id )
                    note =f"\n\n{custom_emoji ('⚠️',"Paste Here")} خرید خودکار ناموفق بود ({auto_err }) — نیاز به تایید/ارسال دستی."
                await notify_admins_and_group (
                context ,
                admin_premium_text (user ,plan ,username ,final ,order_id )+note ,
                reply_markup =order_kb ,
                parse_mode ="HTML",
                order_id =order_id ,
                )
        else :
            shortfall =final -u ["balance"]
            context .user_data ["topup_origin"]="invoice"
            context .user_data ["last_invoice_shortfall_price"]=final
            await query .edit_message_text (
            insufficient_text (shortfall ),reply_markup =insufficient_kb (),parse_mode ="HTML"
            )
        return


    if data =="product_giveaway":
        context .user_data ["state"]=None
        context .user_data ["pending_giveaway"]={}
        await query .edit_message_text (GIVEAWAY_TEXT ,reply_markup =giveaway_plan_kb (),parse_mode ="HTML")
        return

    if data in ("giveaway_1000","giveaway_2000","giveaway_3000","giveaway_4000"):
        stars =int (data .split ("_")[1 ])
        context .user_data ["pending_giveaway"]={
        "stars":stars ,
        "price":apply_first_purchase_discount (user .id ,stars *STARS_PRICE ),
        }
        context .user_data ["state"]="awaiting_giveaway_channel"
        await query .edit_message_text (GIVEAWAY_ASK_CHANNEL_TEXT ,reply_markup =giveaway_ask_channel_kb (),parse_mode ="HTML")
        return

    if data =="giveaway_invoice_cancel":
        context .user_data ["pending_giveaway"]=None
        clear_active_pending_invoice (context )
        context .user_data ["state"]=None
        await query .edit_message_text (CANCELLED_TEXT ,parse_mode ="HTML")
        return

    if data =="giveaway_invoice_confirm":
        order =context .user_data .get ("pending_giveaway",{})
        stars =order .get ("stars",0 )
        channel =order .get ("channel","-")
        final =compute_final_price (order ,user .id )
        u =get_user (user .id )
        if not stars or channel =="-":
            await query .edit_message_text (CANCELLED_TEXT ,parse_mode ="HTML")
            return
        if u ["balance"]>=final :
            u ["balance"]-=final
            consume_discount_if_applied (order ,user .id )
            consume_discount_code_if_active (user .id )
            apply_referral_commission (user .id ,final )
            order_id =new_id ()
            u ["orders"].append (
            f"{custom_emoji ('🥇',"Paste Here")} گیو‌اوی {stars } استارزی - به مبلغ {fmt (final )} تومان"
            )
            u ["orders"]=u ["orders"][-50 :]
            context .user_data ["pending_giveaway"]=None
            clear_active_pending_invoice (context )
            ORDERS [order_id ]={
            "type":"giveaway",
            "chat_id":update .effective_chat .id ,
            "user_id":user .id ,
            "buyer_name":user .full_name ,
            "stars":stars ,
            "channel":channel ,
            "price":final ,
            "profit":order_profit_amount ("stars",final ),
            "status":"pending",
            "created_at":persian_now_str (),
            }
            log_order (order_id ,ORDERS [order_id ])
            save_data ()



            auto_ok ,auto_err ,confirm_links =await buy_stars_giveaway_market (channel ,stars )
            if auto_ok :
                ORDERS [order_id ]["status"]="done"
                mark_order_log_done (order_id )
                save_data ()
                await query .edit_message_text (
                giveaway_done_text (stars ,channel ,final ,order_id ),parse_mode ="HTML"
                )
                await send_report_to_channel (context ,ORDERS [order_id ])
                await notify_admins_and_group (
                context ,
                admin_giveaway_text (user ,stars ,channel ,final ,order_id )
                +f"\n\n{custom_emoji ('🤖',"Paste Here")} خودکار خریداری و ارسال شد (بدون نیاز به تایید).",
                parse_mode ="HTML",
                order_id =order_id ,
                )
            else :
                await query .edit_message_text (giveaway_success_text (stars ,channel ,final ,order_id ),parse_mode ="HTML")
                if confirm_links :
                    ORDERS [order_id ]["confirm_links"]=confirm_links
                    order_kb =pending_link_kb (order_id )
                    note =(
                    f"\n\n{custom_emoji ('🔒',"Paste Here")} لینک تراکنش مخفیه. فقط وقتی روی «نمایش لینک تراکنش» "
                    "بزنی، لینک واقعی برات باز می‌شه و روی پیام می‌نویسه تایید شده توسط تو، تا بقیه دوباره نزنن و تراکنش دوبار پردازش نشه."
                    )
                else :
                    order_kb =admin_order_kb (order_id )
                    note =f"\n\n{custom_emoji ('⚠️',"Paste Here")} خرید خودکار ناموفق بود ({auto_err }) — نیاز به تایید/ارسال دستی."
                await notify_admins_and_group (
                context ,
                admin_giveaway_text (user ,stars ,channel ,final ,order_id )+note ,
                reply_markup =order_kb ,
                parse_mode ="HTML",
                order_id =order_id ,
                )
        else :
            shortfall =final -u ["balance"]
            context .user_data ["topup_origin"]="invoice"
            context .user_data ["last_invoice_shortfall_price"]=final
            await query .edit_message_text (insufficient_text (shortfall ),reply_markup =insufficient_kb (),parse_mode ="HTML")
        return


    if data =="wallet_increase":
        await query .edit_message_text (WALLET_INCREASE_TEXT ,reply_markup =wallet_increase_kb (),parse_mode ="HTML")
        return

    if data =="wallet_back":
        balance =get_user (user .id )["balance"]
        await query .edit_message_text (wallet_text (balance ),reply_markup =wallet_kb (),parse_mode ="HTML")
        return

    if data in ("topup_from_invoice","topup_from_wallet"):
        context .user_data ["topup_origin"]="invoice"if data =="topup_from_invoice"else "wallet"
        context .user_data ["state"]="awaiting_topup_amount"
        await query .edit_message_text (toman_payment_text (),reply_markup =toman_kb (),parse_mode ="HTML")
        return

    if data =="topup_back":
        context .user_data ["state"]=None
        origin =context .user_data .get ("topup_origin")
        if origin =="invoice":
            price =context .user_data .get ("last_invoice_shortfall_price",0 )
            shortfall =max (price -get_user (user .id )["balance"],0 )
            await query .edit_message_text (insufficient_text (shortfall ),reply_markup =insufficient_kb (),parse_mode ="HTML")
        else :
            await query .edit_message_text (WALLET_INCREASE_TEXT ,reply_markup =wallet_increase_kb (),parse_mode ="HTML")
        return

    if data =="card_back":
        context .user_data ["state"]="awaiting_topup_amount"
        await query .edit_message_text (toman_payment_text (),reply_markup =toman_kb (),parse_mode ="HTML")
        return

    if data =="topup_crypto_from_wallet":
        context .user_data ["state"]="awaiting_crypto_topup_amount"
        await query .edit_message_text (CRYPTO_TOPUP_WELCOME_TEXT ,reply_markup =crypto_amount_kb (),parse_mode ="HTML")
        return

    if data =="crypto_topup_back":
        context .user_data ["state"]=None
        context .user_data ["pending_crypto_topup"]=None
        await query .edit_message_text (WALLET_INCREASE_TEXT ,reply_markup =wallet_increase_kb (),parse_mode ="HTML")
        return

    if data =="crypto_details_back":
        context .user_data ["state"]="awaiting_crypto_topup_amount"
        await query .edit_message_text (CRYPTO_TOPUP_WELCOME_TEXT ,reply_markup =crypto_amount_kb (),parse_mode ="HTML")
        return

    if data =="crypto_topup_check":
        pending =context .user_data .get ("pending_crypto_topup")
        if not pending :
            await query .answer ("درخواستی پیدا نشد، لطفا دوباره شروع کن.",show_alert =True )
            return
        amount =pending ["amount"]
        ton_amount =pending ["ton_amount"]
        memo =pending ["memo"]
        created_ts =pending .get ("created_ts",0 )
        await query .answer ("در حال بررسی تراکنش...")
        matched_tx =await find_matching_ton_deposit (memo ,ton_amount ,created_ts )
        if not matched_tx :
            await query .answer (
            f"واریزی با کد {memo } و مقدار {ton_amount } TON هنوز روی شبکه دیده نشده. اگه الان واریز کردی چند دقیقه صبر کن و دوباره بزن.",
            show_alert =True ,
            )
            return
        USED_TON_TX_HASHES .add (matched_tx ["hash"])
        req_id =new_req_id ()
        TOPUP_REQUESTS [req_id ]={
        "user_id":user .id ,
        "chat_id":update .effective_chat .id ,
        "amount":amount ,
        "method":"crypto",
        "memo":memo ,
        "ton_amount":ton_amount ,
        "tx_hash":matched_tx ["hash"],
        }
        caption =admin_crypto_topup_caption (user ,amount ,ton_amount ,memo ,matched_tx ["hash"],req_id )

        for _admin_id in ADMIN_CHAT_IDS :
            try :
                await context .bot .send_message (
                _admin_id ,caption ,reply_markup =admin_topup_kb (req_id ),parse_mode ="HTML"
                )
            except Exception :
                logging .exception ("خطا در ارسال درخواست شارژ ارز دیجیتال به ادمین")

        try :
            group_msg =await context .bot .send_message (
            ORDERS_GROUP_ID ,caption ,reply_markup =admin_topup_kb (req_id ),parse_mode ="HTML"
            )
            TOPUP_REQUESTS [req_id ]["group_msg"]={
            "chat_id":ORDERS_GROUP_ID ,
            "message_id":group_msg .message_id ,
            }
        except Exception :
            logging .exception ("خطا در ارسال درخواست شارژ ارز دیجیتال به گروه")

        save_data ()
        context .user_data ["state"]=None
        context .user_data ["pending_crypto_topup"]=None
        await query .edit_message_text (crypto_awaiting_admin_text (memo ),parse_mode ="HTML")
        return

    if data =="send_receipt":
        context .user_data ["state"]="awaiting_receipt_photo"
        await query .edit_message_text (RECEIPT_PROMPT_TEXT ,reply_markup =receipt_prompt_kb (),parse_mode ="HTML")
        return

    if data =="cardverify_back":
        context .user_data ["state"]="awaiting_topup_amount"
        await query .edit_message_text (toman_payment_text (),reply_markup =toman_kb (),parse_mode ="HTML")
        return

    if data =="receipt_back":
        pending =context .user_data .get ("pending_topup")or {}
        amount =pending .get ("amount",0 )
        context .user_data ["state"]=None
        await query .edit_message_text (
        card_details_text (amount ),reply_markup =card_details_kb (),parse_mode ="HTML"
        )
        return


    if data .startswith ("topup_approve_")or data .startswith ("topup_reject_"):
        req_id =data .split ("_",2 )[2 ]
        req =TOPUP_REQUESTS .get (req_id )

        is_photo_msg =bool (query .message .photo )

        async def _edit_topup_msg (new_text :str )->None :


            if is_photo_msg :
                await query .edit_message_caption (caption =new_text ,parse_mode ="HTML")
            else :
                await query .edit_message_text (text =new_text ,parse_mode ="HTML")

        if not req :
            await query .answer ("قبلا زدن سلتان",show_alert =True )
            return

        old_text =(query .message .caption if is_photo_msg else query .message .text )or ""

        if data .startswith ("topup_approve_"):
            u =get_user (req ["user_id"])
            u ["balance"]+=req ["amount"]
            await unpin_topup_receipt (context ,req )
            TOPUP_REQUESTS .pop (req_id ,None )
            log_entry ={
            "user_id":req ["user_id"],
            "amount":req ["amount"],
            "approved_at":persian_now_str (),
            "ts":time .time (),
            }
            if req .get ("method")=="crypto":
                log_entry ["method"]="crypto"
                log_entry ["memo"]=req .get ("memo")
                log_entry ["tx_hash"]=req .get ("tx_hash")
            TOPUP_LOG .append (log_entry )
            save_data ()
            await _edit_topup_msg (old_text +f"\n\n{custom_emoji ('✅',"Paste Here")} تایید شد")
            try :
                await context .bot .send_message (
                req ["chat_id"],
                approved_text (u ["balance"]),
                parse_mode ="HTML",
                )
            except Exception :
                logging .exception ("خطا در ارسال تایید به کاربر")
        else :
            await unpin_topup_receipt (context ,req )
            TOPUP_REQUESTS .pop (req_id ,None )
            save_data ()
            await _edit_topup_msg (old_text +f"\n\n{custom_emoji ('❌',"Paste Here")} رد شد")
            try :
                await context .bot .send_message (req ["chat_id"],rejected_text (),parse_mode ="HTML")
            except Exception :
                logging .exception ("خطا در ارسال پیام رد به کاربر")
        return

    if data .startswith ("cardverify_approve_")or data .startswith ("cardverify_reject_"):
        req_id =data .split ("_",2 )[2 ]
        req =CARD_VERIFICATION_REQUESTS .get (req_id )

        is_photo_msg =bool (query .message .photo )

        async def _edit_cardverify_msg (new_text :str )->None :
            if is_photo_msg :
                await query .edit_message_caption (caption =new_text ,parse_mode ="HTML")
            else :
                await query .edit_message_text (text =new_text ,parse_mode ="HTML")

        if not req :
            await query .answer ("قبلا زدن سلتان",show_alert =True )
            return

        old_text =(query .message .caption if is_photo_msg else query .message .text )or ""

        if data .startswith ("cardverify_approve_"):
            u =get_user (req ["user_id"])
            u ["card_verified"]=True
            CARD_VERIFICATION_REQUESTS .pop (req_id ,None )
            save_data ()
            await _edit_cardverify_msg (old_text +f"\n\n{custom_emoji ('✅',"Paste Here")} تایید شد")
            try :
                await context .bot .send_message (req ["chat_id"],card_verification_approved_text (),parse_mode ="HTML")
                amount =req .get ("amount",0 )
                await context .bot .send_message (
                req ["chat_id"],card_details_text (amount ),reply_markup =card_details_kb (),parse_mode ="HTML"
                )
            except Exception :
                logging .exception ("خطا در ارسال تایید احراز کارت به کاربر")
        else :
            CARD_VERIFICATION_REQUESTS .pop (req_id ,None )
            save_data ()
            await _edit_cardverify_msg (old_text +f"\n\n{custom_emoji ('❌',"Paste Here")} رد شد")
            try :
                await context .bot .send_message (req ["chat_id"],card_verification_rejected_text (),parse_mode ="HTML")
            except Exception :
                logging .exception ("خطا در ارسال پیام رد احراز کارت به کاربر")
        return


    if data .startswith ("reveal_link_"):
        order_id =data [len ("reveal_link_"):]
        order =ORDERS .get (order_id )
        if not order :
            await query .answer ("این سفارش پیدا نشد یا منقضی شده.",show_alert =True )
            return

        if order .get ("link_confirmed_by"):
            await query .answer (
            f"⚠️ این لینک قبلاً توسط {order .get ('link_confirmed_by_name','---')} تایید شده. "
            "روی لینک نزن، بذار همون شخص انجامش بده.",
            show_alert =True ,
            )
            return

        confirm_links =order .get ("confirm_links")or []
        if not confirm_links :
            await query .answer ("لینکی برای این سفارش ثبت نشده.",show_alert =True )
            return

        confirmer_name =f"@{user .username }"if user .username else user .full_name
        order ["link_confirmed_by"]=user .id
        order ["link_confirmed_by_name"]=confirmer_name
        save_data ()

        base_text =order .get ("notify_text")or (query .message .text or "")
        final_text =(
        base_text
        +f"\n\n{custom_emoji ('✅',"Paste Here")} تایید شده توسط {confirmer_name } (آیدی: {user .id })\n"
        f"{custom_emoji ('⚠️',"Paste Here")} فقط همین نفر روی لینک زیر کلیک کنه؛ بقیه لینک رو نزنید تا تراکنش دوبار ارسال نشه."
        )
        rows =[
        [InlineKeyboardButton (f"تایید تراکنش TON #{i +1 }",icon_custom_emoji_id ="Paste Here",url =link )]
        for i ,link in enumerate (confirm_links )
        ]
        rows .append ([InlineKeyboardButton ("انجام شد",icon_custom_emoji_id ="Paste Here",callback_data =f"order_done_{order_id }",style ='success')])
        revealed_kb =InlineKeyboardMarkup (rows )

        for ref in order .get ("notify_refs",[]):
            try :
                await context .bot .edit_message_text (
                chat_id =ref .get ("chat_id"),
                message_id =ref .get ("message_id"),
                text =final_text ,
                reply_markup =revealed_kb ,
                parse_mode ="HTML",
                )
            except Exception :
                logging .exception ("خطا در ادیت پیام سفارش برای نمایش لینک تراکنش")

        await query .answer ("لینک برات باز شد ✅",show_alert =False )
        return

    if data .startswith ("order_done_"):
        order_id =data [len ("order_done_"):]
        order =ORDERS .get (order_id )
        if not order or order .get ("status")=="done":
            await query .edit_message_text ((query .message .text or "")+f"\n\n{custom_emoji ('✅',"Paste Here")} قبلاً پردازش شده",parse_mode ="HTML")
            return
        order ["status"]="done"
        mark_order_log_done (order_id )

        status_note =""
        auto_ok =True
        if order .get ("type")=="gift":
            auto_ok ,status_note =await auto_send_gift_order (context ,order )

        save_data ()

        done_kb =None
        status_header =f"{custom_emoji ('✅',"Paste Here")} انجام شد"if auto_ok else f"{custom_emoji ('❌',"Paste Here")} ارسال نشد"
        final_text =(query .message .text or "")+f"\n\n{status_header }"+status_note
        await query .edit_message_text (final_text ,reply_markup =done_kb ,parse_mode ="HTML")


        clicked_chat_id =query .message .chat_id
        clicked_message_id =query .message .message_id
        for ref in order .get ("notify_refs",[]):
            ref_chat_id =ref .get ("chat_id")
            ref_message_id =ref .get ("message_id")
            is_clicked =ref_chat_id ==clicked_chat_id and ref_message_id ==clicked_message_id
            if not is_clicked :
                try :
                    if ref_chat_id ==ORDERS_GROUP_ID :
                        await context .bot .edit_message_text (
                        chat_id =ref_chat_id ,message_id =ref_message_id ,text =final_text ,reply_markup =done_kb ,parse_mode ="HTML"
                        )
                    else :
                        await context .bot .edit_message_text (
                        chat_id =ref_chat_id ,message_id =ref_message_id ,text =f"{custom_emoji ('✅',"Paste Here")} توی گروه پردازش شد {custom_emoji ('⚡',"Paste Here")}"
                        ,parse_mode ="HTML")
                except Exception :
                    logging .exception ("خطا در ادیت کردن نسخه‌ی دیگه‌ی پیام سفارش")
            if ref_chat_id ==ORDERS_GROUP_ID :
                try :
                    await context .bot .unpin_chat_message (chat_id =ORDERS_GROUP_ID ,message_id =ref_message_id )
                except Exception :
                    logging .exception ("خطا در آنپین کردن پیام سفارش توی گروه")

        try :
            if order ["type"]=="premium":
                msg =premium_done_text (
                order ["plan"],order ["username"],order ["price"],order_id
                )
            elif order ["type"]=="ton":
                msg =ton_done_text (
                order ["amount"],order ["wallet"],order ["price"],order_id
                )
            elif order ["type"]=="stars":
                msg =stars_done_text (
                order ["count"],order ["username"],order ["price"],order_id
                )
            elif order ["type"]=="giveaway":
                msg =giveaway_done_text (
                order ["stars"],order ["channel"],order ["price"],order_id
                )
            elif order ["type"]=="referral_reward":
                msg =referral_reward_done_text (
                order ["key"],order ["username"],order_id
                )
            else :
                msg =gift_done_text (
                order ["key"],order ["username"],order ["price"],order_id
                )
            await context .bot .send_message (
            order ["chat_id"],msg ,reply_markup =buy_product_kb (),parse_mode ="HTML"
            )
        except Exception :
            logging .exception ("خطا در ارسال پیام انجام سفارش به کاربر")


        await send_report_to_channel (context ,order )
        return


    if data =="track_have_code":
        context .user_data ["state"]="awaiting_tracking_code"
        await query .edit_message_text (TRACK_ASK_CODE_TEXT ,reply_markup =track_ask_code_kb (),parse_mode ="HTML")
        return

    if data =="track_back":
        context .user_data ["state"]=None
        await query .edit_message_text (TRACK_TEXT ,reply_markup =track_kb (),parse_mode ="HTML")
        return


    if data =="referral_back":
        context .user_data ["state"]=None
        await query .edit_message_text (referral_text (user ),reply_markup =invite_kb (),parse_mode ="HTML")
        return

    if data =="referral_claim_reward":
        if not REFERRAL_POINTS_ENABLED :
            await query .answer (
            f"❌ سیستم جایزه دعوت در حال حاضر توسط مدیریت غیرفعال شده است.",
            show_alert =True ,
            )
            return
        if get_user (user .id )["score"]<REFERRAL_POINTS_REQUIRED :
            await query .answer (
            f"هنوز امتیاز کافی نداری! برای دریافت جایزه به {REFERRAL_POINTS_REQUIRED } امتیاز رفرال نیاز داری.",
            show_alert =True ,
            )
            return
        await query .edit_message_text (
        referral_reward_select_text (),reply_markup =referral_reward_select_kb ()
        ,parse_mode ="HTML")
        return

    if data =="referral_reward_select_back":
        context .user_data ["state"]=None
        await query .edit_message_text (
        referral_reward_select_text (),reply_markup =referral_reward_select_kb ()
        ,parse_mode ="HTML")
        return

    if data .startswith ("referral_reward_")and data [len ("referral_reward_"):]in REFERRAL_REWARD_GIFTS :
        key =data [len ("referral_reward_"):]
        context .user_data ["pending_referral_reward"]={"key":key ,"username":None }
        context .user_data ["state"]="awaiting_referral_username"
        await query .edit_message_text (ASK_USERNAME_TEXT ,reply_markup =ask_referral_username_kb (),parse_mode ="HTML")
        return

    if data =="referral_username_self":
        if user .username :
            username ="@"+user .username
            context .user_data ["pending_referral_reward"]["username"]=username
            context .user_data ["state"]=None
            await query .edit_message_text (
            confirm_username_text (username ),reply_markup =confirm_referral_username_kb (),parse_mode ="HTML"
            )
        else :
            context .user_data ["state"]="awaiting_referral_username"
            await query .edit_message_text (
            "شما در تلگرام یوزرنیم ندارید.\n"
            "لطفا یوزرنیم شخص مورد نظر را با @ ارسال کنید.",
            reply_markup =InlineKeyboardMarkup ([[
            InlineKeyboardButton ("برگشت",callback_data ="referral_reward_select_back",icon_custom_emoji_id ="Paste Here",style ='danger'),
            ]]),
            )
        return

    if data =="referral_confirm_no":
        context .user_data ["state"]="awaiting_referral_username"
        await query .edit_message_text (ASK_USERNAME_TEXT ,reply_markup =ask_referral_username_kb (),parse_mode ="HTML")
        return

    if data =="referral_confirm_yes":
        r =context .user_data .get ("pending_referral_reward",{})
        key =r .get ("key","")
        username =r .get ("username","-")
        await query .edit_message_text (
        referral_reward_invoice_text (key ,username ),reply_markup =referral_reward_invoice_kb ()
        ,parse_mode ="HTML")
        return

    if data =="referral_invoice_cancel":
        context .user_data ["pending_referral_reward"]=None
        context .user_data ["state"]=None
        await query .edit_message_text (CANCELLED_TEXT ,parse_mode ="HTML")
        return

    if data =="referral_invoice_confirm":
        r =context .user_data .get ("pending_referral_reward",{})
        key =r .get ("key","")
        username =r .get ("username","-")
        u =get_user (user .id )
        if not REFERRAL_POINTS_ENABLED :
            context .user_data ["pending_referral_reward"]=None
            context .user_data ["state"]=None
            await query .answer (
            f"❌ سیستم جایزه دعوت در حال حاضر توسط مدیریت غیرفعال شده است.",
            show_alert =True ,
            )
            await query .edit_message_text (referral_text (user ),reply_markup =invite_kb (),parse_mode ="HTML")
            return
        if u ["score"]<REFERRAL_POINTS_REQUIRED :
            context .user_data ["pending_referral_reward"]=None
            context .user_data ["state"]=None
            await query .edit_message_text (
            f"{custom_emoji ('❌',"Paste Here")} امتیاز رفرال شما کافی نیست.",reply_markup =invite_kb ()
            ,parse_mode ="HTML")
            return
        u ["score"]-=REFERRAL_POINTS_REQUIRED
        order_id =new_id ()
        u ["orders"].append (f"{custom_emoji ('🎁',"Paste Here")} جایزه رفرال - {gift_label (key )} - رایگان")
        u ["orders"]=u ["orders"][-50 :]
        context .user_data ["pending_referral_reward"]=None
        ORDERS [order_id ]={
        "type":"referral_reward",
        "chat_id":update .effective_chat .id ,
        "user_id":user .id ,
        "buyer_name":user .full_name ,
        "key":key ,
        "username":username ,
        "price":0 ,
        "profit":-round (GIFTS .get (key ,{}).get ("price",0 )/(1 +PROFIT_PERCENT .get ("gift",0 )/100 ))if PROFIT_PERCENT .get ("gift")else 0 ,
        "status":"pending",
        "created_at":persian_now_str (),
        }
        log_order (order_id ,ORDERS [order_id ])
        save_data ()
        await query .edit_message_text (referral_reward_success_text (key ,username ,order_id ),parse_mode ="HTML")
        await notify_admins_and_group (
        context ,
        admin_referral_reward_text (user ,key ,username ,order_id ),
        reply_markup =admin_order_kb (order_id ),
        parse_mode ="HTML",
        order_id =order_id ,
        )
        return


    if data =="support_indirect":
        context .user_data ["state"]="awaiting_support_message"
        await query .edit_message_text (SUPPORT_INDIRECT_TEXT ,reply_markup =support_indirect_kb (),parse_mode ="HTML")
        return

    if data =="support_back":
        context .user_data ["state"]=None
        await query .edit_message_text (SUPPORT_TEXT ,reply_markup =support_kb (),parse_mode ="HTML")
        return

    if data .startswith ("support_reply_"):
        ticket_id =data [len ("support_reply_"):]
        if ticket_id not in SUPPORT_TICKETS :
            await query .answer ("این تیکت قبلا پاسخ داده شده یا پیدا نشد.",show_alert =True )
            return
        ADMIN_WAITING_SUPPORT_REPLY [update .effective_chat .id ]=ticket_id
        await query .edit_message_text (
        (query .message .text or "")+"\n\nپاسخ خود را بگید"
        )
        return


    if data =="product_stars":
        context .user_data ["state"]="awaiting_stars_amount"
        context .user_data ["pending_stars"]={}
        await query .edit_message_text (STARS_BUY_TEXT ,reply_markup =stars_back_kb (),parse_mode ="HTML")
        return

    if data =="stars_back_to_amount":
        context .user_data ["state"]="awaiting_stars_amount"
        context .user_data ["pending_stars"]={}
        await query .edit_message_text (STARS_BUY_TEXT ,reply_markup =stars_back_kb (),parse_mode ="HTML")
        return

    if data =="stars_buy_by_balance":
        balance =get_user (user .id )["balance"]
        if balance <=0 :
            await query .answer (STARS_NO_BALANCE_TEXT ,show_alert =True )
            return
        unit_price =apply_first_purchase_discount (user .id ,STARS_PRICE )
        count =balance //unit_price if unit_price >0 else 0
        if count <STARS_MIN :
            await query .answer (STARS_BALANCE_NOT_ENOUGH_TEXT ,show_alert =True )
            return
        price =count *unit_price
        context .user_data ["pending_stars"]={"count":count ,"price":price }
        context .user_data ["state"]="awaiting_stars_username"
        await query .edit_message_text (
        stars_by_balance_text (count ,price ),reply_markup =ask_stars_username_kb (),parse_mode ="HTML"
        )
        return

    if data =="stars_username_self":
        if user .username :
            username ="@"+user .username
            context .user_data .setdefault ("pending_stars",{})["username"]=username
            context .user_data ["state"]=None
            await query .edit_message_text (
            confirm_username_text (username ),reply_markup =confirm_stars_username_kb (),parse_mode ="HTML"
            )
        else :
            context .user_data ["state"]="awaiting_stars_username"
            await query .edit_message_text (
            "شما در تلگرام یوزرنیم ندارید.\n"
            "لطفا یوزرنیم شخص مورد نظر را با @ ارسال کنید.",
            reply_markup =InlineKeyboardMarkup ([[
            InlineKeyboardButton ("برگشت",callback_data ="stars_back_to_amount",icon_custom_emoji_id ="Paste Here",style ='danger'),
            ]]),
            )
        return

    if data =="stars_confirm_no":
        context .user_data ["state"]="awaiting_stars_username"
        await query .edit_message_text (STARS_ASK_USERNAME_TEXT ,reply_markup =ask_stars_username_kb (),parse_mode ="HTML")
        return

    if data =="stars_confirm_yes":
        s =(context .user_data .get ("pending_stars")or {})
        count =s .get ("count",0 )
        username =s .get ("username","-")
        s ["price"]=apply_first_purchase_discount (user .id ,count *STARS_PRICE )
        s ["discount_applied"]=False
        price =s ["price"]
        disc =get_user (user .id )["discount_balance"]
        await query .edit_message_text (
        stars_invoice_text (count ,username ,price ,disc ,price ),
        reply_markup =stars_invoice_kb (False ),
        parse_mode ="HTML",
        )
        return

    if data =="stars_invoice_discount":
        s =(context .user_data .get ("pending_stars")or {})
        s ["discount_applied"]=not s .get ("discount_applied",False )
        count =s .get ("count",0 )
        username =s .get ("username","-")
        price =s .get ("price",count *STARS_PRICE )
        disc =get_user (user .id )["discount_balance"]
        final =compute_final_price (s ,user .id )
        await query .edit_message_text (
        stars_invoice_text (count ,username ,price ,disc ,final ),
        reply_markup =stars_invoice_kb (s ["discount_applied"]),
        parse_mode ="HTML",
        )
        return

    if data =="stars_invoice_cancel":
        context .user_data ["pending_stars"]=None
        clear_active_pending_invoice (context )
        context .user_data ["state"]=None
        await query .edit_message_text (CANCELLED_TEXT ,parse_mode ="HTML")
        return

    if data =="stars_invoice_confirm":
        s =(context .user_data .get ("pending_stars")or {})
        count =s .get ("count",0 )
        username =s .get ("username","-")
        if not count or username =="-":
            await query .answer ("این سفارش قبلاً پردازش شده یا نامعتبره.",show_alert =True )
            return
        price =s .get ("price",count *STARS_PRICE )
        final =compute_final_price (s ,user .id )
        u =get_user (user .id )
        if u ["balance"]>=final :
            u ["balance"]-=final
            consume_discount_if_applied (s ,user .id )
            consume_discount_code_if_active (user .id )
            apply_referral_commission (user .id ,final )
            order_id =new_id ()
            u ["orders"].append (f"{custom_emoji ('⭐️',"Paste Here")} خرید {count } استارز - به مبلغ {fmt (final )} تومان")
            u ["orders"]=u ["orders"][-50 :]
            context .user_data ["pending_stars"]=None
            clear_active_pending_invoice (context )
            ORDERS [order_id ]={
            "type":"stars",
            "chat_id":update .effective_chat .id ,
            "user_id":user .id ,
            "buyer_name":user .full_name ,
            "count":count ,
            "username":username ,
            "price":final ,
            "profit":order_profit_amount ("stars",final ),
            "status":"pending",
            "created_at":persian_now_str (),
            }
            log_order (order_id ,ORDERS [order_id ])
            save_data ()



            auto_ok ,auto_err ,confirm_links =await buy_stars_market (username ,count )
            if auto_ok :
                ORDERS [order_id ]["status"]="done"
                mark_order_log_done (order_id )
                save_data ()
                await query .edit_message_text (
                stars_done_text (count ,username ,final ,order_id ),parse_mode ="HTML"
                )
                await send_report_to_channel (context ,ORDERS [order_id ])
                await notify_admins_and_group (
                context ,
                admin_stars_text (user ,count ,username ,final ,order_id )
                +f"\n\n{custom_emoji ('🤖',"Paste Here")} خودکار خریداری و ارسال شد (بدون نیاز به تایید).",
                parse_mode ="HTML",
                order_id =order_id ,
                )
            else :
                await query .edit_message_text (stars_success_text (count ,username ,final ,order_id ),parse_mode ="HTML")
                if confirm_links :
                    ORDERS [order_id ]["confirm_links"]=confirm_links
                    order_kb =pending_link_kb (order_id )
                    note =(
                    f"\n\n{custom_emoji ('🔒',"Paste Here")} لینک تراکنش مخفیه. فقط وقتی روی «نمایش لینک تراکنش» "
                    "بزنی، لینک واقعی برات باز می‌شه و روی پیام می‌نویسه تایید شده توسط تو، تا بقیه دوباره نزنن و تراکنش دوبار پردازش نشه."
                    )
                else :
                    order_kb =admin_order_kb (order_id )
                    note =f"\n\n{custom_emoji ('⚠️',"Paste Here")} خرید خودکار ناموفق بود ({auto_err }) — نیاز به تایید/ارسال دستی."
                await notify_admins_and_group (
                context ,
                admin_stars_text (user ,count ,username ,final ,order_id )+note ,
                reply_markup =order_kb ,
                parse_mode ="HTML",
                order_id =order_id ,
                )
        else :
            shortfall =final -u ["balance"]
            context .user_data ["topup_origin"]="invoice"
            context .user_data ["last_invoice_shortfall_price"]=final
            await query .edit_message_text (insufficient_text (shortfall ),reply_markup =insufficient_kb (),parse_mode ="HTML")
        return


    if data =="product_tonbal":
        context .user_data ["state"]="awaiting_tonbal_amount"
        context .user_data ["pending_tonbal"]={}
        await query .edit_message_text (TONBAL_BUY_TEXT ,reply_markup =tonbal_back_kb (),parse_mode ="HTML")
        return

    if data =="tonbal_back_to_amount":
        context .user_data ["state"]="awaiting_tonbal_amount"
        context .user_data ["pending_tonbal"]={}
        await query .edit_message_text (TONBAL_BUY_TEXT ,reply_markup =tonbal_back_kb (),parse_mode ="HTML")
        return

    if data =="tonbal_confirm_no":
        context .user_data ["state"]="awaiting_tonbal_username"
        await query .edit_message_text (TONBAL_ASK_USERNAME_TEXT ,reply_markup =tonbal_username_back_kb (),parse_mode ="HTML")
        return

    if data =="tonbal_confirm_yes":
        order =context .user_data .get ("pending_tonbal",{})
        order ["discount_applied"]=False
        amount =order .get ("amount",0 )
        price =order .get ("price",0 )
        username =order .get ("username","-")
        disc =get_user (user .id )["discount_balance"]
        await query .edit_message_text (
        tonbal_invoice_text (amount ,username ,price ,disc ,price ),
        reply_markup =tonbal_invoice_kb (False ),
        parse_mode ="HTML",
        )
        return

    if data =="tonbal_invoice_cancel":
        context .user_data ["pending_tonbal"]=None
        clear_active_pending_invoice (context )
        context .user_data ["state"]=None
        await query .edit_message_text (CANCELLED_TEXT ,parse_mode ="HTML")
        return

    if data =="tonbal_invoice_confirm":
        order =context .user_data .get ("pending_tonbal",{})
        amount =order .get ("amount",0 )
        price =order .get ("price",0 )
        username =order .get ("username","-")
        if not amount or username =="-":
            await query .answer ("این سفارش قبلاً پردازش شده یا نامعتبره.",show_alert =True )
            return
        final =compute_final_price (order ,user .id )
        u =get_user (user .id )
        if u ["balance"]>=final :
            u ["balance"]-=final
            consume_discount_if_applied (order ,user .id )
            consume_discount_code_if_active (user .id )
            apply_referral_commission (user .id ,final )
            order_id =new_id ()
            u ["orders"].append (
            f"{custom_emoji ('🥇',"Paste Here")} شارژ تون بالانس {amount } TON - به مبلغ {fmt (final )} تومان"
            )
            u ["orders"]=u ["orders"][-50 :]
            context .user_data ["pending_tonbal"]=None

            ORDERS [order_id ]={
            "type":"tonbal",
            "chat_id":update .effective_chat .id ,
            "user_id":user .id ,
            "buyer_name":user .full_name ,
            "amount":amount ,
            "username":username ,
            "price":final ,
            "profit":order_profit_amount ("tonbal",final ),
            "status":"pending",
            "created_at":persian_now_str (),
            }
            log_order (order_id ,ORDERS [order_id ])
            save_data ()

            since_ts =time .time ()
            auto_ok ,auto_err ,confirm_links ,dest_info =await buy_ton_balance_market (username ,amount )
            if auto_ok :
                ORDERS [order_id ]["status"]="done"
                mark_order_log_done (order_id )
                save_data ()
                await query .edit_message_text (
                tonbal_done_text (amount ,username ,final ,order_id ),parse_mode ="HTML"
                )
                await send_report_to_channel (context ,ORDERS [order_id ])
                tx_hash ="-"
                if dest_info :
                    tx_hash =await find_outgoing_tx_hash (dest_info ["address"],dest_info ["amount"],since_ts )
                ORDERS [order_id ]["tx_hash"]=tx_hash
                save_data ()
                await notify_admins_and_group (
                context ,
                admin_tonbal_text (user ,amount ,username ,final ,order_id ,tx_hash )
                +f"\n\n{custom_emoji ('🤖',"Paste Here")} خودکار انجام و ارسال شد (بدون نیاز به تایید).",
                parse_mode ="HTML",
                order_id =order_id ,
                )
            else :
                await query .edit_message_text (tonbal_success_text (amount ,username ,final ,order_id ),parse_mode ="HTML")
                if confirm_links :
                    ORDERS [order_id ]["confirm_links"]=confirm_links
                    order_kb =pending_link_kb (order_id )
                    note =(
                    f"\n\n{custom_emoji ('🔒',"Paste Here")} لینک تراکنش مخفیه. فقط وقتی روی «نمایش لینک تراکنش» "
                    "بزنی، لینک واقعی برات باز می‌شه و روی پیام می‌نویسه تایید شده توسط تو، تا بقیه دوباره نزنن و تراکنش دوبار پردازش نشه."
                    )
                else :
                    order_kb =admin_order_kb (order_id )
                    note =f"\n\n{custom_emoji ('⚠️',"Paste Here")} شارژ خودکار ناموفق بود ({auto_err }) — نیاز به تایید/ارسال دستی."
                await notify_admins_and_group (
                context ,
                admin_tonbal_text (user ,amount ,username ,final ,order_id )+note ,
                reply_markup =order_kb ,
                parse_mode ="HTML",
                order_id =order_id ,
                )
        else :
            shortfall =final -u ["balance"]
            context .user_data ["state"]=None
            await query .edit_message_text (insufficient_text (shortfall ),reply_markup =insufficient_kb (),parse_mode ="HTML")
        return

    if data =="product_buy_ton":
        context .user_data ["state"]="awaiting_ton_amount"
        context .user_data ["pending_ton"]={}
        await query .edit_message_text (TON_BUY_TEXT ,reply_markup =ton_back_kb (),parse_mode ="HTML")
        return

    if data =="ton_back_to_amount":
        context .user_data ["state"]="awaiting_ton_amount"
        context .user_data ["pending_ton"]={}
        await query .edit_message_text (TON_BUY_TEXT ,reply_markup =ton_back_kb (),parse_mode ="HTML")
        return

    if data =="ton_memo_yes":
        context .user_data ["state"]="awaiting_ton_memo"
        await query .edit_message_text (TON_MEMO_INPUT_TEXT ,reply_markup =ton_memo_input_kb (),parse_mode ="HTML")
        return

    if data =="ton_memo_input_back":
        context .user_data ["state"]=None
        await query .edit_message_text (TON_MEMO_QUESTION_TEXT ,reply_markup =ton_memo_kb (),parse_mode ="HTML")
        return

    if data =="ton_memo_skip":
        ton =context .user_data .get ("pending_ton",{})
        amount =ton .get ("amount",0 )
        wallet =ton .get ("wallet","-")
        ton ["memo"]="ندارد"
        ton ["price"]=int (amount *TON_PRICE )
        ton ["discount_applied"]=False
        price =ton ["price"]
        disc =get_user (user .id )["discount_balance"]
        await query .edit_message_text (
        ton_invoice_text (amount ,wallet ,"ندارد",price ,disc ,price ),
        reply_markup =ton_invoice_kb (False ),
        parse_mode ="HTML",
        )
        return

    if data =="ton_memo_back":
        context .user_data ["state"]="awaiting_ton_wallet"
        await query .edit_message_text (TON_WALLET_TEXT ,reply_markup =ton_wallet_back_kb (),parse_mode ="HTML")
        return

    if data =="ton_invoice_discount":
        ton =context .user_data .get ("pending_ton",{})
        ton ["discount_applied"]=not ton .get ("discount_applied",False )
        amount =ton .get ("amount",0 )
        wallet =ton .get ("wallet","-")
        memo =ton .get ("memo","ندارد")
        price =ton .get ("price",int (amount *TON_PRICE ))
        disc =get_user (user .id )["discount_balance"]
        final =compute_final_price (ton ,user .id )
        await query .edit_message_text (
        ton_invoice_text (amount ,wallet ,memo ,price ,disc ,final ),
        reply_markup =ton_invoice_kb (ton ["discount_applied"]),
        parse_mode ="HTML",
        )
        return

    if data =="ton_invoice_cancel":
        context .user_data ["pending_ton"]=None
        clear_active_pending_invoice (context )
        context .user_data ["state"]=None
        await query .edit_message_text (CANCELLED_TEXT ,parse_mode ="HTML")
        return

    if data =="ton_invoice_confirm":
        ton =context .user_data .get ("pending_ton",{})
        amount =ton .get ("amount",0 )
        wallet =ton .get ("wallet","-")
        memo =ton .get ("memo","ندارد")
        price =ton .get ("price",int (amount *TON_PRICE ))
        final =compute_final_price (ton ,user .id )
        u =get_user (user .id )
        if u ["balance"]>=final :
            u ["balance"]-=final
            consume_discount_if_applied (ton ,user .id )
            consume_discount_code_if_active (user .id )
            apply_referral_commission (user .id ,final )
            order_id =new_id ()
            u ["orders"].append (
            f"{custom_emoji ('💱',"Paste Here")} خرید ارز تون - به مبلغ {fmt (final )} تومان"
            )
            u ["orders"]=u ["orders"][-50 :]
            context .user_data ["pending_ton"]=None
            clear_active_pending_invoice (context )
            ORDERS [order_id ]={
            "type":"ton",
            "chat_id":update .effective_chat .id ,
            "user_id":user .id ,
            "buyer_name":user .full_name ,
            "amount":amount ,
            "wallet":wallet ,
            "memo":memo ,
            "price":final ,
            "profit":order_profit_amount ("ton",final ),
            "status":"pending",
            "created_at":persian_now_str (),
            }
            log_order (order_id ,ORDERS [order_id ])
            save_data ()





            since_ts =time .time ()
            auto_ok ,status_note =await auto_send_ton_order (ORDERS [order_id ])
            if auto_ok :
                ORDERS [order_id ]["status"]="done"
                mark_order_log_done (order_id )
                save_data ()
                await query .edit_message_text (
                ton_done_text (amount ,wallet ,final ,order_id ),parse_mode ="HTML"
                )
                await send_report_to_channel (context ,ORDERS [order_id ])
                tx_hash =await find_outgoing_tx_hash (wallet ,int (round (amount *1_000_000_000 )),since_ts )
                ORDERS [order_id ]["tx_hash"]=tx_hash
                save_data ()
                await notify_admins_and_group (
                context ,
                admin_ton_text (user ,amount ,wallet ,memo ,final ,order_id ,tx_hash )
                +f"\n\n{custom_emoji ('🤖',"Paste Here")} خودکار ارسال شد (بدون نیاز به تایید).",
                parse_mode ="HTML",
                order_id =order_id ,
                )
            else :
                await query .edit_message_text (ton_success_text (amount ,wallet ,final ,order_id ),parse_mode ="HTML")
                await notify_admins_and_group (
                context ,
                admin_ton_text (user ,amount ,wallet ,memo ,final ,order_id )+status_note ,
                reply_markup =admin_order_kb (order_id ),
                parse_mode ="HTML",
                order_id =order_id ,
                )
        else :
            shortfall =final -u ["balance"]
            context .user_data ["topup_origin"]="invoice"
            context .user_data ["last_invoice_shortfall_price"]=final
            await query .edit_message_text (insufficient_text (shortfall ),reply_markup =insufficient_kb (),parse_mode ="HTML")
        return


    if data =="admin_panel_back":
        context .user_data ["state"]=None
        await query .edit_message_text (admin_panel_text (),reply_markup =admin_panel_kb (),parse_mode ="HTML")
        return


    if data =="admin_profit_menu":
        await query .edit_message_text (admin_profit_menu_text (),reply_markup =admin_profit_menu_kb (),parse_mode ="HTML")
        return

    if data =="admin_affiliate_menu":
        context .user_data ["state"]=None
        await query .edit_message_text (admin_affiliate_menu_text (),reply_markup =admin_affiliate_menu_kb (),parse_mode ="HTML")
        return

    if data =="admin_affiliate_set_percent":
        context .user_data ["state"]="admin_awaiting_affiliate_percent"
        await query .edit_message_text (admin_ask_affiliate_percent_text (),reply_markup =admin_affiliate_percent_ask_kb (),parse_mode ="HTML")
        return

    if data =="admin_affiliate_list":
        await query .edit_message_text (admin_affiliate_list_text (),reply_markup =admin_affiliate_back_kb (),parse_mode ="HTML")
        return

    if data =="admin_profit_menu_back":
        context .user_data ["state"]=None
        await query .edit_message_text (admin_profit_menu_text (),reply_markup =admin_profit_menu_kb (),parse_mode ="HTML")
        return

    if data =="admin_profit_stars":
        await query .edit_message_text (admin_profit_stars_text (),reply_markup =admin_profit_detail_kb ("stars"),parse_mode ="HTML")
        return

    if data =="admin_profit_ton":
        await query .edit_message_text (admin_profit_ton_text (),reply_markup =admin_profit_detail_kb ("ton"),parse_mode ="HTML")
        return

    if data =="admin_profit_gift":
        await query .edit_message_text (admin_profit_gift_text (),reply_markup =admin_profit_detail_kb ("gift"),parse_mode ="HTML")
        return

    if data =="admin_profit_premium":
        await query .edit_message_text (admin_profit_premium_text (),reply_markup =admin_profit_detail_kb ("premium"),parse_mode ="HTML")
        return

    if data .startswith ("admin_set_profit_"):
        product =data [len ("admin_set_profit_"):]
        fa_names ={"stars":"استارز","ton":"تون","gift":"گیفت استارز","premium":"پرمیوم"}
        context .user_data ["state"]=f"admin_awaiting_profit_{product }"
        await query .edit_message_text (
        admin_ask_profit_text (fa_names .get (product ,product )),
        reply_markup =admin_profit_ask_kb (product ),
        parse_mode ="HTML")
        return

    if data =="admin_add_balance":
        context .user_data ["state"]="admin_awaiting_addbalance_userid"
        await query .edit_message_text (
        admin_add_balance_ask_userid_text (),reply_markup =admin_add_balance_ask_kb ()
        ,parse_mode ="HTML")
        return

    if data =="admin_sub_balance":
        context .user_data ["state"]="admin_awaiting_subbalance_userid"
        await query .edit_message_text (
        admin_sub_balance_ask_userid_text (),reply_markup =admin_sub_balance_ask_kb ()
        ,parse_mode ="HTML")
        return

    if data =="admin_block_user":
        context .user_data ["state"]="admin_awaiting_block_userid"
        await query .edit_message_text (
        admin_block_user_ask_userid_text (),reply_markup =admin_block_user_ask_kb ()
        ,parse_mode ="HTML")
        return

    if data =="admin_unblock_user":
        context .user_data ["state"]="admin_awaiting_unblock_userid"
        await query .edit_message_text (
        admin_unblock_user_ask_userid_text (),reply_markup =admin_unblock_user_ask_kb ()
        ,parse_mode ="HTML")
        return

    if data =="admin_subbalance_confirm":
        target_uid =context .user_data .get ("subbalance_uid")
        amount =context .user_data .get ("subbalance_amount")
        context .user_data ["state"]=None
        context .user_data ["subbalance_uid"]=None
        context .user_data ["subbalance_amount"]=None
        if not target_uid or not amount :
            await query .edit_message_text (admin_sub_balance_cancel_text (),reply_markup =admin_back_kb (),parse_mode ="HTML")
            return
        u =get_user (target_uid )
        if u ["balance"]<amount :
            await query .edit_message_text (
            admin_sub_balance_insufficient_text (target_uid ,amount ,u ["balance"]),
            reply_markup =admin_back_kb (),
            parse_mode ="HTML")
            return
        u ["balance"]-=amount
        save_data ()
        await query .edit_message_text (
        admin_sub_balance_done_text (target_uid ,amount ,u ["balance"]),
        reply_markup =admin_back_kb (),
        parse_mode ="HTML")
        try :
            await context .bot .send_message (
            target_uid ,user_balance_deduct_text (amount ),parse_mode ="HTML"
            )
        except Exception :
            logging .exception ("خطا در اطلاع‌رسانی کاهش موجودی به کاربر")
        return

    if data =="admin_subbalance_cancel":
        context .user_data ["state"]=None
        context .user_data ["subbalance_uid"]=None
        context .user_data ["subbalance_amount"]=None
        await query .edit_message_text (admin_sub_balance_cancel_text (),reply_markup =admin_back_kb (),parse_mode ="HTML")
        return

    if data =="admin_reset_confirm":
        await query .edit_message_text (
        f"{custom_emoji ('⚠️',"Paste Here")} هشدار!\n\nاین عمل برگشت‌ناپذیر است.\n"
        "تمام کاربران، موجودی‌ها، سفارش‌ها و داده‌های ذخیره‌شده کاملاً پاک می‌شوند.\n"
        "(لاگ دائمی سفارش‌ها و واریزی‌ها برای گزارش مالیاتی پاک نمی‌شه.)\n\n"
        "آیا مطمئن هستید؟",
        reply_markup =admin_reset_confirm_kb (),
        parse_mode ="HTML")
        return

    if data =="admin_reset_yes":
        USERS .clear ()
        USER_NAMES .clear ()
        ORDERS .clear ()
        TOPUP_REQUESTS .clear ()
        PENDING_REFERRALS .clear ()
        PENDING_AFFILIATES .clear ()
        AFFILIATES .clear ()
        SUPPORT_TICKETS .clear ()
        ADMIN_WAITING_REJECT .clear ()
        ADMIN_WAITING_SUPPORT_REPLY .clear ()
        BLOCKED_USERS .clear ()

        try :
            if os .path .exists (DATA_FILE ):
                os .remove (DATA_FILE )
        except Exception :
            logging .exception ("خطا در پاک کردن فایل داده")
        save_data ()
        await query .edit_message_text (
        f"{custom_emoji ('✅',"Paste Here")} تمام داده‌های ربات پاک شد.\n\nکاربران باید دوباره /start بزنند.",
        reply_markup =admin_back_kb (),
        parse_mode ="HTML")
        return

    if data =="admin_toggle_bot":
        BOT_ENABLED =not BOT_ENABLED
        save_data ()
        await query .edit_message_text (admin_panel_text (),reply_markup =admin_panel_kb (),parse_mode ="HTML")
        return

    if data =="admin_toggle_referral_points":
        REFERRAL_POINTS_ENABLED =not REFERRAL_POINTS_ENABLED
        save_data ()
        await query .edit_message_text (admin_panel_text (),reply_markup =admin_panel_kb (),parse_mode ="HTML")
        return


    if data =="admin_broadcast":
        context .user_data ["state"]="admin_awaiting_broadcast_text"
        await query .edit_message_text (ADMIN_BROADCAST_ASK_TEXT ,reply_markup =admin_broadcast_ask_kb (),parse_mode ="HTML")
        return


    if data =="admin_create_discount":
        context .user_data ["state"]="admin_awaiting_discount_code"
        context .user_data ["pending_discount"]={"products":[]}
        await query .edit_message_text (admin_ask_discount_code_text (),reply_markup =admin_back_kb (),parse_mode ="HTML")
        return

    if data =="admin_discount_products_all":
        pending =context .user_data .get ("pending_discount")or {}
        pending ["products"]=[]
        context .user_data ["pending_discount"]=pending
        await query .edit_message_text (
        admin_discount_products_prompt_text ([]),
        reply_markup =admin_discount_products_kb ([]),
        parse_mode ="HTML",
        )
        return

    if data in (
    "admin_discount_product_premium",
    "admin_discount_product_stars",
    "admin_discount_product_gift",
    "admin_discount_product_ton",
    "admin_discount_product_giveaway",
    ):
        key =data .rsplit ("_",1 )[-1 ]
        pending =context .user_data .get ("pending_discount")or {}
        selected =[p for p in pending .get ("products",[])if p in DISCOUNT_PRODUCT_ORDER ]
        if key in selected :
            selected .remove (key )
        else :
            selected .append (key )
        pending ["products"]=selected
        context .user_data ["pending_discount"]=pending
        await query .edit_message_text (
        admin_discount_products_prompt_text (selected ),
        reply_markup =admin_discount_products_kb (selected ),
        parse_mode ="HTML",
        )
        return

    if data =="admin_discount_products_done":
        pending =context .user_data .get ("pending_discount")or {}
        code_key =pending .get ("code")
        display =pending .get ("display",code_key )
        percent =pending .get ("percent")
        hours =pending .get ("hours")
        limit =pending .get ("limit")
        products =[p for p in pending .get ("products",[])if p in DISCOUNT_PRODUCT_ORDER ]
        if not code_key or percent is None or hours is None or limit is None :
            context .user_data ["state"]=None
            await query .edit_message_text (
            "یه مشکلی پیش اومد، از اول شروع کن.",reply_markup =admin_back_kb (),parse_mode ="HTML"
            )
            return
        DISCOUNT_CODES [code_key ]={
        "display":display ,
        "percent":percent ,
        "created_at":time .time (),
        "expires_at":time .time ()+hours *3600 ,
        "hours":hours ,
        "limit":limit ,
        "used_count":0 ,
        "products":products ,
        }
        context .user_data ["state"]=None
        context .user_data ["pending_discount"]=None
        save_data ()
        await query .edit_message_text (
        admin_discount_created_text (display ,percent ,hours ,limit ,products ),
        reply_markup =admin_back_kb (),
        parse_mode ="HTML",
        )
        return

    if data =="admin_create_giftcode":
        context .user_data ["state"]="admin_awaiting_giftcode_code"
        context .user_data ["pending_giftcode"]={}
        await query .edit_message_text (admin_ask_giftcode_code_text (),reply_markup =admin_back_kb ())
        return


    if data =="admin_deactivate_code":
        context .user_data ["state"]="admin_awaiting_deactivate_code"
        await query .edit_message_text (admin_ask_deactivate_code_text (),reply_markup =admin_back_kb ())
        return

    if data .startswith ("admin_giftcode_pick_"):
        key =data [len ("admin_giftcode_pick_"):]
        pending =context .user_data .get ("pending_giftcode")or {}
        code_key =pending .get ("code")
        limit =pending .get ("limit")
        if not code_key or not limit or key not in GIFTS or not GIFTS [key ].get ("gift_id"):
            context .user_data ["state"]=None
            context .user_data ["pending_giftcode"]=None
            await query .edit_message_text ("یه مشکلی پیش اومد، از اول شروع کن.",reply_markup =admin_back_kb ())
            return
        GIFT_CODES [code_key ]={
        "gift_key":key ,
        "created_at":persian_now_str (),
        "used_by":[],
        "limit":limit ,
        "used_count":0 ,
        }
        context .user_data ["state"]=None
        context .user_data ["pending_giftcode"]=None
        save_data ()
        await query .edit_message_text (
        admin_giftcode_created_text (code_key ,key ,limit ),reply_markup =admin_back_kb ()
        ,parse_mode ="HTML")
        return

    if data =="admin_broadcast_no":
        context .user_data ["state"]="admin_awaiting_broadcast_text"
        await query .edit_message_text (ADMIN_BROADCAST_ASK_TEXT ,reply_markup =admin_broadcast_ask_kb (),parse_mode ="HTML")
        return

    if data =="admin_broadcast_yes":
        broadcast_text =context .user_data .get ("broadcast_text","")
        success ,fail =0 ,0
        for uid in list (USERS .keys ()):
            try :
                await context .bot .send_message (uid ,broadcast_message_text (broadcast_text ),parse_mode ="HTML")
                success +=1
            except Exception :
                fail +=1
        context .user_data ["broadcast_text"]=None
        await query .edit_message_text (
        broadcast_done_text (success ,fail ),reply_markup =admin_back_kb ()
        ,parse_mode ="HTML")
        return


    if data =="admin_view_users":
        await query .edit_message_text (view_users_text (),reply_markup =admin_back_kb (),parse_mode ="HTML")
        return


    if data =="admin_stats":
        await query .edit_message_text (admin_stats_text (),reply_markup =admin_back_kb (),parse_mode ="HTML")
        return


    if data =="admin_balance_ranking":
        await query .edit_message_text (admin_balance_ranking_text (),reply_markup =admin_back_kb (),parse_mode ="HTML")
        return


    if data =="admin_daily_cardtocard":
        await query .edit_message_text (admin_daily_cardtocard_text (),reply_markup =admin_back_kb (),parse_mode ="HTML")
        return


    if data =="admin_tax_report":
        if not ORDER_LOG :
            await query .answer ("هنوز هیچ سفارشی ثبت نشده.",show_alert =True )
            return
        buf =io .StringIO ()
        writer =csv .writer (buf )
        writer .writerow (["order_id","type","user_id","buyer_name","price_toman","profit_toman","status","created_at"])
        total_price =0
        total_profit =0
        for e in ORDER_LOG :
            price =e .get ("price",0 )
            profit =e .get ("profit",0 )
            total_price +=price
            total_profit +=profit
            writer .writerow ([
            e .get ("order_id",""),e .get ("type",""),e .get ("user_id",""),
            e .get ("buyer_name",""),price ,profit ,e .get ("status",""),e .get ("created_at",""),
            ])
        file_bytes =io .BytesIO (buf .getvalue ().encode ("utf-8-sig"))
        file_bytes .name =f"orders_tax_report_{int (time .time ())}.csv"
        caption =(
        f"{custom_emoji ('🧾',"Paste Here")} گزارش کامل سفارش‌ها ({fmt (len (ORDER_LOG ))} سفارش)\n\n"
        f"{custom_emoji ('💼',"Paste Here")} جمع کل مبلغ سفارش‌ها: {fmt (total_price )} تومان\n"
        f"{custom_emoji ('💰',"Paste Here")} جمع کل سود خالص: {fmt (total_profit )} تومان\n\n"
        f"{custom_emoji ('💵',"Paste Here")} جمع کل واریزی‌های تایید شده: {fmt (sum (t .get ('amount',0 )for t in TOPUP_LOG ))} تومان"
        )
        await context .bot .send_document (chat_id ,document =file_bytes ,filename =file_bytes .name ,caption =caption )
        return


    if data =="admin_price_menu":
        await query .edit_message_text (ADMIN_PRICE_MENU_TEXT ,reply_markup =admin_price_menu_kb (),parse_mode ="HTML")
        return

    if data =="admin_price_menu_back":
        context .user_data ["state"]=None
        await query .edit_message_text (ADMIN_PRICE_MENU_TEXT ,reply_markup =admin_price_menu_kb (),parse_mode ="HTML")
        return

    if data =="admin_price_giftnft":
        await query .answer (f"این بخش بزودی فعال می‌شود ⏳",show_alert =True )
        return


    if data =="admin_price_stars":
        await query .edit_message_text (admin_stars_price_text (),reply_markup =admin_stars_price_kb (),parse_mode ="HTML")
        return

    if data =="admin_change_stars_price":
        context .user_data ["state"]="admin_awaiting_stars_price"
        await query .edit_message_text (
        admin_ask_stars_price_text (),reply_markup =admin_stars_price_ask_kb ()
        ,parse_mode ="HTML")
        return

    if data =="admin_price_stars_back":
        context .user_data ["state"]=None
        await query .edit_message_text (admin_stars_price_text (),reply_markup =admin_stars_price_kb (),parse_mode ="HTML")
        return


    if data =="admin_price_ton":
        await query .edit_message_text (admin_ton_price_text (),reply_markup =admin_ton_price_kb (),parse_mode ="HTML")
        return

    if data =="admin_change_ton_price":
        context .user_data ["state"]="admin_awaiting_ton_price"
        await query .edit_message_text (
        admin_ask_ton_price_text (),reply_markup =admin_ton_price_ask_kb ()
        ,parse_mode ="HTML")
        return

    if data =="admin_price_ton_back":
        context .user_data ["state"]=None
        await query .edit_message_text (admin_ton_price_text (),reply_markup =admin_ton_price_kb (),parse_mode ="HTML")
        return


    if data =="admin_price_premium":
        await query .edit_message_text (admin_premium_price_text (),reply_markup =admin_premium_price_kb (),parse_mode ="HTML")
        return

    if data =="admin_change_premium_price":
        await query .edit_message_text (
        ADMIN_PREMIUM_PLAN_SELECT_TEXT ,reply_markup =admin_premium_plan_select_kb ()
        ,parse_mode ="HTML")
        return

    if data =="admin_price_premium_back":
        context .user_data ["state"]=None
        await query .edit_message_text (admin_premium_price_text (),reply_markup =admin_premium_price_kb (),parse_mode ="HTML")
        return

    if data in ("admin_premium_plan_3","admin_premium_plan_6","admin_premium_plan_12"):
        plan =data .split ("_")[-1 ]
        context .user_data ["state"]=f"admin_awaiting_premium_price_{plan }"
        await query .edit_message_text (
        admin_ask_premium_price_text (plan ),reply_markup =admin_premium_price_ask_kb ()
        ,parse_mode ="HTML")
        return

    if data =="admin_premium_plan_select_back":
        context .user_data ["state"]=None
        await query .edit_message_text (
        ADMIN_PREMIUM_PLAN_SELECT_TEXT ,reply_markup =admin_premium_plan_select_kb ()
        ,parse_mode ="HTML")
        return


    if data =="admin_price_giftstars":
        await query .edit_message_text (ADMIN_GIFT_PRICE_LIST_TEXT ,reply_markup =admin_gift_price_list_kb (),parse_mode ="HTML")
        return

    if data =="admin_gift_price_list_back":
        context .user_data ["state"]=None
        await query .edit_message_text (ADMIN_GIFT_PRICE_LIST_TEXT ,reply_markup =admin_gift_price_list_kb (),parse_mode ="HTML")
        return

    if data .startswith ("admin_gift_price_detail_back_"):
        key =data [len ("admin_gift_price_detail_back_"):]
        context .user_data ["state"]=None
        await query .edit_message_text (
        admin_gift_price_detail_text (key ),reply_markup =admin_gift_price_detail_kb (key )
        ,parse_mode ="HTML")
        return

    if data .startswith ("admin_change_gift_price_"):
        key =data [len ("admin_change_gift_price_"):]
        context .user_data ["state"]=f"admin_awaiting_gift_price_{key }"
        await query .edit_message_text (
        admin_ask_gift_price_text (key ),reply_markup =admin_gift_price_ask_kb (key )
        ,parse_mode ="HTML")
        return

    if data .startswith ("admin_gift_price_"):
        key =data [len ("admin_gift_price_"):]
        if key in GIFTS :
            await query .edit_message_text (
            admin_gift_price_detail_text (key ),reply_markup =admin_gift_price_detail_kb (key )
            ,parse_mode ="HTML")
        return

async def update_prices_job (context :ContextTypes .DEFAULT_TYPE )->None :
    global BASE_TON_PRICE ,BASE_STARS_PRICE ,TETHER_PRICE
    if not HAS_HTTPX :
        return
    try :
        async with httpx .AsyncClient (timeout =8 )as client :
            r =await client .get (TON_PRICE_API_URL )
            data =r .json ()
            result =data .get ("result",{})


            usdt_irr =float (result .get ("USDT",{}).get ("irr",0 )or 0 )
            if usdt_irr <=0 :
                logging .warning ("قیمت تتر از API نامعتبر بود.")
                return
            new_tether_price =round (usdt_irr )+TETHER_MARKUP_TOMAN


            gram_usdt =float (result .get ("GRAM",{}).get ("usdt",0 )or 0 )
            if gram_usdt <=0 :
                logging .warning ("قیمت تون (GRAM) از API نامعتبر بود.")
                return
            new_base_ton =round (gram_usdt *new_tether_price )

            tether_changed =new_tether_price !=TETHER_PRICE
            TETHER_PRICE =new_tether_price
            BASE_TON_PRICE =new_base_ton

            if tether_changed :

                BASE_STARS_PRICE =round (STARS_USDT_COST *TETHER_PRICE )
                for plan ,cost in PREMIUM_USDT_COST .items ():
                    BASE_PREMIUM_PRICES [plan ]=round (cost *TETHER_PRICE )

                recalc_prices ()
                logging .info (
                f"قیمت تتر: {fmt (TETHER_PRICE )} تومان | "
                f"تون: {fmt (BASE_TON_PRICE )} تومان (پایه) ← {fmt (TON_PRICE )} تومان (فروش) | "
                f"استارز: {fmt (BASE_STARS_PRICE )} تومان (پایه) ← {fmt (STARS_PRICE )} تومان (فروش)"
                )
    except Exception as e :
        logging .warning (f"خطا در دریافت قیمت از API: {e }")

async def autosave_job (context :ContextTypes .DEFAULT_TYPE )->None :
    save_data ()

def daily_report_text (day_start :datetime ,orders_count :int ,revenue :int ,profit :int ,
topup_count :int ,topup_total :int ,new_users :int )->str :
    return (
    f"{custom_emoji ('🥇',"Paste Here")} <b>گزارش روزانه</b> {custom_emoji ('🥇',"Paste Here")}\n"
    f"{custom_emoji ('📅',"Paste Here")} {day_start .strftime ('%Y-%m-%d')}\n\n"
    f"{custom_emoji ('🥇',"Paste Here")} تعداد سفارش‌های تکمیل‌شده: <b>{fmt (orders_count )}</b>\n"
    f"{custom_emoji ('💰',"Paste Here")} درآمد: <b>{fmt (revenue )}</b> تومان\n"
    f"{custom_emoji ('💰',"Paste Here")} سود خالص: <b>{fmt (profit )}</b> تومان\n\n"
    f"{custom_emoji ('💳',"Paste Here")} واریزی‌های کارت‌به‌کارت: <b>{fmt (topup_count )}</b> مورد، جمعاً <b>{fmt (topup_total )}</b> تومان\n"
    f"{custom_emoji ('🥇',"Paste Here")} کاربران جدید: <b>{fmt (new_users )}</b> نفر"
    )

def balance_report_text (stars_bal :int ,ton_bal :float )->str :
    return (
    f"{custom_emoji ('🥇',"Paste Here")} <b>گزارش موجودی</b> {custom_emoji ('🥇',"Paste Here")}\n\n"
    f"{custom_emoji ('⭐',"Paste Here")} موجودی استارز ربات: <b>{fmt (stars_bal )}</b>\n"
    f"{custom_emoji ('💱',"Paste Here")} موجودی ولت TON: <b>{ton_bal :.3f}</b> TON"
    )

def low_balance_alert_text (stars_bal :int ,ton_bal :float ,stars_low :bool ,ton_low :bool )->str :
    lines =[f"{custom_emoji ('⚠️',"Paste Here")} <b>هشدار موجودی کم</b>\n"]
    if stars_low :
        lines .append (
        f"{custom_emoji ('⭐',"Paste Here")} موجودی استارز ربات کم شده: "
        f"<b>{fmt (stars_bal )}</b> (حد هشدار: {fmt (LOW_STARS_THRESHOLD )})"
        )
    if ton_low :
        lines .append (
        f"{custom_emoji ('💱',"Paste Here")} موجودی ولت TON کم شده: "
        f"<b>{ton_bal :.3f}</b> TON (حد هشدار: {LOW_TON_THRESHOLD })"
        )
    lines .append (f"\n{custom_emoji ('🥇',"Paste Here")} هر چه سریع‌تر شارژ کن تا سفارش‌ها معطل نمونن.")
    return "\n".join (lines )

async def daily_report_job (context :ContextTypes .DEFAULT_TYPE )->None :

    now_tehran =datetime .now (TEHRAN_TZ )
    day_end =now_tehran .replace (hour =0 ,minute =0 ,second =0 ,microsecond =0 )
    day_start =day_end -timedelta (days =1 )
    start_ts ,end_ts =day_start .timestamp (),day_end .timestamp ()

    day_orders =[e for e in ORDER_LOG if e .get ("status")=="done"and start_ts <=e .get ("ts",0 )<end_ts ]
    revenue =sum (e .get ("price",0 )for e in day_orders )
    profit =sum (e .get ("profit",0 )for e in day_orders )

    day_topups =[t for t in TOPUP_LOG if start_ts <=t .get ("ts",0 )<end_ts ]
    topup_total =sum (t .get ("amount",0 )for t in day_topups )

    new_users =sum (1 for u in USERS .values ()if start_ts <=u .get ("joined_ts",0 )<end_ts )

    text =daily_report_text (day_start ,len (day_orders ),revenue ,profit ,len (day_topups ),topup_total ,new_users )
    await notify_admins_and_group (context ,text ,parse_mode ="HTML")

async def balance_report_job (context :ContextTypes .DEFAULT_TYPE )->None :

    stars_bal =await get_admin_star_balance (context )
    ton_bal =await get_admin_ton_balance ()
    text =balance_report_text (stars_bal ,ton_bal )
    await notify_admins_and_group (context ,text ,parse_mode ="HTML")

async def low_balance_check_job (context :ContextTypes .DEFAULT_TYPE )->None :

    stars_bal =await get_admin_star_balance (context )
    ton_bal =await get_admin_ton_balance ()
    stars_low =stars_bal <LOW_STARS_THRESHOLD
    ton_low =HAS_HTTPX and ton_bal <LOW_TON_THRESHOLD
    if not stars_low and not ton_low :
        return
    text =low_balance_alert_text (stars_bal ,ton_bal ,stars_low ,ton_low )
    await notify_admins_and_group (context ,text ,parse_mode ="HTML")

async def inline_query_handler (update :Update ,context :ContextTypes .DEFAULT_TYPE )->None :




    results =[
    InlineQueryResultCachedPhoto (
    id ="premium_price",
    photo_file_id =PREMIUM_INLINE_PHOTO_ID ,
    title ="قیمت تلگرام پریمیوم 💎",
    caption =PREMIUM_TEXT ,
    parse_mode ="HTML",
    )
    ]
    try :
        await update .inline_query .answer (results ,cache_time =30 ,is_personal =False )
    except Exception :
        logging .exception ("خطا در پاسخ به inline query")


def main ()->None :
    load_data ()

    app =Application .builder ().token (BOT_TOKEN ).build ()
    app .add_handler (CommandHandler ("start",start ))
    app .add_handler (CommandHandler ("charg",charg_command ))
    app .add_handler (CommandHandler ("giftids",giftids_command ))
    app .add_handler (CommandHandler ("check",check_command ))
    app .add_handler (CommandHandler ("gift",gift_send_command ))
    app .add_handler (PreCheckoutQueryHandler (charg_precheckout_handler ))
    app .add_handler (MessageHandler (filters .SUCCESSFUL_PAYMENT ,charg_successful_payment_handler ))
    app .add_handler (MessageHandler (filters .PHOTO &filters .ChatType .PRIVATE ,photo_handler ))
    app .add_handler (MessageHandler (filters .TEXT &~filters .COMMAND &filters .ChatType .PRIVATE ,text_handler ))
    app .add_handler (CallbackQueryHandler (callback_router ))
    app .add_handler (InlineQueryHandler (inline_query_handler ))

    if app .job_queue :
        app .job_queue .run_repeating (autosave_job ,interval =120 ,first =60 )

        app .job_queue .run_repeating (update_prices_job ,interval =10 ,first =5 )


        app .job_queue .run_daily (daily_report_job ,time =dt_time (hour =0 ,minute =0 ,tzinfo =TEHRAN_TZ ))


        app .job_queue .run_repeating (balance_report_job ,interval =6 *3600 ,first =10 )


        app .job_queue .run_repeating (low_balance_check_job ,interval =12 *3600 ,first =30 )
    else :
        logging .warning (
        "JobQueue در دسترس نیست؛ ذخیره خودکار فعال نشد. "
        "برای فعال‌سازی نصب کن: pip install \"python-telegram-bot[job-queue]\" --upgrade"
        )

    print ("ربات GiftIx در حال اجراست... برای توقف Ctrl+C بزن.")
    print (f"داده‌ها در فایل ذخیره می‌شن: {DATA_FILE }")
    app .run_polling ()
    save_data ()

if __name__ =="__main__":
    main ()
