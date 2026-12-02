


































import importlib .util
import json
import os
import asyncio
from pathlib import Path

from dotenv import load_dotenv
from telethon import TelegramClient, events, types, functions

load_dotenv()



def _env (name ,default ="Paste Here"):
    return os .getenv (name ,default )

def _int_env (name ,default =0 ):
    try :
        return int (_env (name ,str (default )))
    except (TypeError ,ValueError ):
        return default

def _safe_doc_id (value ):
    try :
        return int (value )
    except (TypeError ,ValueError ):
        return 0
API_ID =_int_env ("API_ID")
API_HASH =_env ("API_HASH")
SESSION_NAME =_env ("SESSION_NAME")
REPORTS_CHANNEL =_env ("REPORTS_CHANNEL")


STAR_BOT_PATH =os .path .join (os .path .dirname (os .path .abspath (__file__ )),"Star.py")



_SELF_DIR =Path (os .path .dirname (os .path .abspath (__file__ )))
HIDDEN_GIFT_QUEUE_DIR =_SELF_DIR /"hidden_gift_queue"
HIDDEN_GIFT_RESULTS_DIR =_SELF_DIR /"hidden_gift_results"
HIDDEN_GIFT_QUEUE_DIR .mkdir (exist_ok =True )
HIDDEN_GIFT_RESULTS_DIR .mkdir (exist_ok =True )



HEADER_EMOJIS =[("🛍","Paste Here"),("✅","Paste Here")]
BUYER_EMOJI =("🥇","Paste Here")
ORDER_PREFIX =("🥇","Paste Here")
QTY_PREFIX =("🥇","Paste Here")
AMOUNT_PREFIX =("💳","Paste Here")
TIME_EMOJI =("⏳","Paste Here")
FOOTER_EMOJI =("🥇","Paste Here")
FREE_PRICE_EMOJI =("🎁","Paste Here")


TYPE_ICON ={
"premium":("💎","Paste Here"),
"ton":("💱","Paste Here"),
"stars":("⭐️","Paste Here"),
"giveaway":("🥇","Paste Here"),
"referral_reward":("🎁","Paste Here"),
"gift":("🎁","Paste Here"),
}
STARS_QTY_EMOJI =("🌟","Paste Here")
GIFT_STAR_EMOJI =("⭐️","Paste Here")



ORDER_TYPE_KEYWORDS =[
("پرمیوم تلگرام","premium"),
("خرید ارز تون","ton"),
("استارز تلگرام","stars"),
("جایزه رفرال","referral_reward"),
("گیو‌اوی استارزی","giveaway"),
("گیفت استارز","gift"),
]



FALLBACK_GIFT_ICON_BY_NAME ={
"تدی":"Paste Here",
"قلب":"Paste Here",
"گل رز":"Paste Here",
"کادو":"Paste Here",
"سفینه":"Paste Here",
"جام":"Paste Here",
"شامپاین":"Paste Here",
"گل":"Paste Here",

"حلقه":"Paste Here",
"الماس":"Paste Here",
"قلب ولن":"Paste Here",
"خرس ولن":"Paste Here",
"خرس روز زن":"Paste Here",
"خرس پولدار":"Paste Here",
"خرس کریسمسی":"Paste Here",
"خرس کارگر":"Paste Here",
"تدی خرگوش":"Paste Here",
"تدی دلقک":"Paste Here",
"تدی جام جهانی":"Paste Here",
}


def _load_gift_icon_map ()->dict :


    try :
        spec =importlib .util .spec_from_file_location ("star_bot_module",STAR_BOT_PATH )
        star =importlib .util .module_from_spec (spec )
        spec .loader .exec_module (star )
        mapping ={g ["name"]:g ["icon"]for g in star .GIFTS .values ()if g .get ("icon")}
        if mapping :
            print (f"[INFO] مپ آیکون {len (mapping )} گیفت مستقیم از Star.py خونده شد.")
            return mapping
    except Exception as ex :
        print (f"[WARN] نتونستم GIFTS رو مستقیم از Star.py بخونم ({ex })؛ از نسخه‌ی دستی fallback استفاده می‌شه.")
    return dict (FALLBACK_GIFT_ICON_BY_NAME )


GIFT_ICON_BY_NAME =_load_gift_icon_map ()

client =TelegramClient (SESSION_NAME ,API_ID ,API_HASH )


def _utf16_len (s :str )->int :
    return len (s .encode ("utf-16-le"))//2


def _detect_order_type (full_text :str )->str :
    for keyword ,order_type in ORDER_TYPE_KEYWORDS :
        if keyword in full_text :
            return order_type
    return "gift"


def _detect_gift_name (full_text :str ):

    for name in GIFT_ICON_BY_NAME :
        if f"گیفت {name } ("in full_text :
            return name
    return None


def build_entities_with_custom_emoji (text :str ,entities ):

    new_entities =[
    e for e in (entities or [])
    if not isinstance (e ,types .MessageEntityCustomEmoji )
    ]

    order_type =_detect_order_type (text )
    gift_name =_detect_gift_name (text )if order_type in ("gift","referral_reward")else None
    gift_icon_id =GIFT_ICON_BY_NAME .get (gift_name )if gift_name else None

    type_char ,type_id =TYPE_ICON .get (order_type ,TYPE_ICON ["gift"])
    if order_type =="gift"and gift_icon_id :

        type_id =gift_icon_id

    cursor =0

    for line in text .split ("\n"):
        if "گزارش"in line :
            expected =list (HEADER_EMOJIS )
        elif "خریدار"in line :
            expected =[BUYER_EMOJI ]
        elif "سفارش"in line :
            expected =[ORDER_PREFIX ,(type_char ,type_id )]
        elif "تعداد"in line :
            expected =[QTY_PREFIX ]
            if order_type =="stars":
                expected .append (STARS_QTY_EMOJI )
            elif order_type in ("gift","referral_reward"):
                expected .append (GIFT_STAR_EMOJI )
        elif "مبلغ"in line :
            expected =[AMOUNT_PREFIX ]
            if "رایگان"in line :
                expected .append (FREE_PRICE_EMOJI )
        elif "⏳"in line :
            expected =[TIME_EMOJI ]
        elif "@"in line :
            expected =[FOOTER_EMOJI ]
        else :
            expected =[]

        local_pos =0
        for char ,doc_id in expected :
            doc_id =_safe_doc_id (doc_id )
            if not doc_id :
                continue
            idx =line .find (char ,local_pos )
            if idx ==-1 :
                continue
            offset =cursor +_utf16_len (line [:idx ])
            length =_utf16_len (char )
            new_entities .append (
            types .MessageEntityCustomEmoji (
            offset =offset ,
            length =length ,
            document_id =int (doc_id ),
            )
            )
            local_pos =idx +len (char )

        cursor +=_utf16_len (line )+1

    new_entities .sort (key =lambda e :(e .offset ,e .length ))
    return new_entities


async def send_hidden_gift (username :str ,gift_id :int ,comment :str |None =None ):




    peer =await client .get_input_entity (username )

    message =types .TextWithEntities (text =comment ,entities =[])if comment else None
    invoice =types .InputInvoiceStarGift (
    hide_name =True ,
    peer =peer ,
    gift_id =int (gift_id ),
    message =message ,
    )

    form =await client (functions .payments .GetPaymentFormRequest (invoice =invoice ))
    await client (functions .payments .SendStarsFormRequest (form_id =form .form_id ,invoice =invoice ))


async def process_hidden_gift_queue ():

    while True :
        try :
            for req_file in sorted (HIDDEN_GIFT_QUEUE_DIR .glob ("*.json")):
                req_id =req_file .stem
                result_path =HIDDEN_GIFT_RESULTS_DIR /f"{req_id }.json"
                try :
                    data =json .loads (req_file .read_text (encoding ="utf-8"))
                    await send_hidden_gift (data ["username"],data ["gift_id"],data .get ("comment"))
                    result ={"status":"ok"}
                    print (f"[DEBUG] گیفت مخفی برای {data .get ('username')} با موفقیت فرستاده شد (req {req_id })")
                except Exception as ex :
                    result ={"status":"error","error":str (ex )}
                    print (f"[ERROR] ارسال گیفت مخفی (req {req_id }) ناموفق بود: {ex }")
                finally :
                    try :
                        result_tmp =result_path .with_suffix (".tmp")
                        result_tmp .write_text (json .dumps (result ,ensure_ascii =False ),encoding ="utf-8")
                        result_tmp .replace (result_path )
                    except Exception :
                        pass
                    try :
                        req_file .unlink ()
                    except Exception :
                        pass
        except Exception as ex :
            print (f"[ERROR] خطا در حلقه‌ی صف گیفت مخفی: {ex }")
        await asyncio .sleep (1.5 )


@client .on (events .NewMessage (chats =REPORTS_CHANNEL ))
async def on_report_message (event ):
    msg =event .message
    text =msg .raw_text or ""

    if "گزارش #خرید_موفق"not in text :
        return

    new_entities =build_entities_with_custom_emoji (text ,msg .entities )

    try :
        await client .edit_message (
        event .chat_id ,
        msg .id ,
        text ,
        formatting_entities =new_entities ,
        )
        print (f"[DEBUG] پیام {msg .id } کل متنش با موفقیت ادیت شد")
    except Exception as ex :
        print (f"[ERROR] خطا در ادیت پیام {msg .id }: {ex }")


if __name__ =="__main__":
    print ("یوزربات ادیت گزارش‌ها + صف گیفت مخفی روشن شد؛ منتظر پیام جدید...")
    with client :
        client .loop .create_task (process_hidden_gift_queue ())
        client .run_until_disconnected ()
