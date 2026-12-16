"""Every word the bot says, in Arabic and English.

Edit here to change copy. Nothing else in the code holds user-facing text, and
both languages must have the same keys (tests/selftest.py checks that).
"""

STRINGS = {
    "ar": {
        "start_admin": (
            "أهلاً بيك في <b>FairDrawSa7b</b> 🎲\n\n"
            "بوت سحوبات عادل: بيتحقق من الاشتراك، بيسحب بنتيجة تقدر تتحقق منها بنفسك، "
            "وبينشر الهاش قبل السحب والبذرة بعده.\n\n"
            "ضيفني مشرف في الجروب واكتب /panel هناك."
        ),
        "start_user": (
            "أهلاً بيك في <b>FairDrawSa7b</b> 🎲\n\n"
            "أنا بوت سحوبات. المشرف هو اللي بيعمل السحب من /panel جوه الجروب، "
            "وانت بتشترك بزرار واحد."
        ),
        "panel_title": "⚙️ <b>إعداد السحب</b>\n\n📝 الاسم: {title}\n🎁 الجايزة: {prize}\n🏆 الفائزين: {winners}\n👥 الحد الأقصى: {maxp}\n⏳ المدة: {duration}\n🌐 اللغة: {langname}\n\nاضغط أي زر لتعديله.",
        "value_unset": "غير محدد ❌",
        "value_open": "مفتوح",
        "value_none": "بدون وقت",
        "minutes": "{n} دقيقة",
        "lang_name": "عربي",
        "btn_set_title": "✏️ الاسم",
        "btn_set_prize": "🎁 الجايزة",
        "btn_set_winners": "🏆 الفائزين ({n})",
        "btn_set_max": "👥 الحد الأقصى ({n})",
        "btn_set_duration": "⏳ المدة ({n})",
        "btn_set_lang": "🌐 اللغة ({n})",
        "btn_send": "🚀 إرسال السحب للجروب",
        "btn_close": "✖️ إغلاق",
        "ask_title": "✏️ اكتب اسم السحب:",
        "ask_prize": "🎁 اكتب الجايزة:",
        "ask_winners": "🏆 عدد الفائزين:",
        "ask_max": "👥 الحد الأقصى للمشاركين (0 يعني مفتوح):",
        "ask_duration": "⏳ المدة بالدقايق (0 يعني بدون وقت):",
        "saved": "✅ اتحفظ.",
        "bad_number": "❌ لازم رقم صحيح.",
        "need_title_prize": "⚠️ حدد الاسم والجايزة الأول.",
        "too_many_winners": "⚠️ عدد الفائزين أكبر من الحد الأقصى للمشاركين.",
        "giveaway_sent": "✅ السحب اتنشر.",
        "giveaway_send_failed": "⚠️ اتخزن بس مش قدر ينشر في الجروب: {err}",
        "gv_body": (
            "🎰 <b>{title}</b>\n\n"
            "🎁 الجايزة: <b>{prize}</b>\n"
            "🏆 الفائزين: <b>{winners}</b>\n"
            "👥 المشاركين: <b>{count}</b> / {maxp}\n"
            "⏳ ينتهي: {end}\n\n"
            "🔐 إثبات العدالة: <code>{commit_short}</code>\n"
            "الهاش منشور قبل السحب، والبذرة تتنشر بعده.\n\n"
            "دوس انضمام للمشاركة."
        ),
        "gv_ends_none": "لما المشرف يسحب",
        "btn_join": "🎉 انضمام",
        "btn_remind": "⏰ فكرني",
        "btn_draw": "🎲 اسحب دلوقتي",
        "btn_cancel": "🛑 إلغاء",
        "btn_proof": "🔍 اتأكد بنفسك",
        "joined": "✅ تم تسجيلك!",
        "already_joined": "⚠️ انت مسجل بالفعل.",
        "full": "😔 السحب كمل.",
        "closed": "⚠️ السحب ده انتهى.",
        "not_active": "⚠️ مفيش سحب شغال هنا.",
        "need_channel": "❌ لازم تنضم للقناة الأول:\n{link}",
        "channel_failed": "⚠️ مقدرتش أتحقق من الاشتراك دلوقتي، جرب تاني بعد شوية.",
        "remind_ack": "⏰ تمام، هنزلك تنبيه قبل ما السحب يقفل.",
        "remind_set": "⏰ هنفكرك قبل ما السحب يقفل.",
        "drawing": "🎲 جاري السحب...",
        "no_participants": "😅 مفيش مشاركين.",
        "all_left": "❌ كل المشاركين خرجوا من القناة.",
        "admin_only": "❌ للمشرفين فقط.",
        "cancelled": "🛑 اتلغى السحب.",
        "already_ended": "⚠️ السحب ده اتسحب خلاص.",
        "result_title": "🏆 <b>نتيجة {title}</b>\n\n",
        "result_line": "{n}. <b>{name}</b>\n",
        "result_footer": "\n🎁 الجايزة: <b>{prize}</b>\n👥 المشاركين: <b>{count}</b>\n🔐 البذرة: <code>{seed}</code>\n🧾 هاش المشاركين: <code>{phash}</code>",
        "result_excluded": "\n🚫 اتشالوا لخروجهم من القناة: <b>{n}</b>",
        "result_pending": "⏳ السحب بيتحقق من الاشتراكات، النتيجة تظهر بعد شوية.",
        "stats": "📊 <b>إحصائيات</b>\n\nالسحوبات: {total}\nشغالة دلوقتي: {active}\nخلصت: {ended}\nالمشاركين في آخر سحب: {last}",
        "help_admin": (
            "الأوامر:\n"
            "/panel لوحة التحكم (في الجروب)\n"
            "/stats إحصائيات\n"
            "/setchannel @channel قناة الاشتراك الإجباري\n"
            "/clearchannel شيل شرط الاشتراك\n"
            "/lang تغيير لغة البوت"
        ),
        "help_user": "اكتب /start وابعتلي أي حاجة لو محتاج مساعدة.",
        "setchannel_ok": "✅ شرط الاشتراك بقى: {channel}",
        "setchannel_clear": "✅ اتشال شرط الاشتراك.",
        "setchannel_usage": "اكتب: /setchannel @اسم_القناة",
        "lang_switched": "✅ اللغة بقت عربي.",
        "error_generic": "⚠️ حصل خطأ، جرب تاني.",
        "proof_text": "🔍 <b>إثبات العدالة</b>\n\nالهاش المنشور قبل السحب:\n<code>{commit}</code>\n\nالبذرة بعد السحب:\n<code>{seed}</code>\n\nهاش المشاركين:\n<code>{phash}</code>\n\nاتأكد بنفسك: {url}",
        "no_seed_yet": "🔐 الهاش المنشور: <code>{commit}</code>\n\nالبذرة تتنشر بعد السحب، وبعدها تقدر تتحقق من كل حاجة.",
        "join_hint_private": "ضيفني مشرف في الجروب.",
    },
    "en": {
        "start_admin": (
            "Welcome to <b>FairDrawSa7b</b> 🎲\n\n"
            "Fair giveaways: every entry is checked against the channel, the draw is "
            "verifiable by anyone, and the hash goes out before the draw while the seed "
            "follows it.\n\n"
            "Add me as an admin in a group, then type /panel there."
        ),
        "start_user": (
            "Welcome to <b>FairDrawSa7b</b> 🎲\n\n"
            "I run giveaways. The group admin starts one with /panel, and you enter "
            "with a single button."
        ),
        "panel_title": "⚙️ <b>Giveaway setup</b>\n\n📝 Title: {title}\n🎁 Prize: {prize}\n🏆 Winners: {winners}\n👥 Entry cap: {maxp}\n⏳ Duration: {duration}\n🌐 Language: {langname}\n\nTap a button to change it.",
        "value_unset": "not set ❌",
        "value_open": "open",
        "value_none": "no timer",
        "minutes": "{n} min",
        "lang_name": "English",
        "btn_set_title": "✏️ Title",
        "btn_set_prize": "🎁 Prize",
        "btn_set_winners": "🏆 Winners ({n})",
        "btn_set_max": "👥 Entry cap ({n})",
        "btn_set_duration": "⏳ Duration ({n})",
        "btn_set_lang": "🌐 Language ({n})",
        "btn_send": "🚀 Post the giveaway",
        "btn_close": "✖️ Close",
        "ask_title": "✏️ Send me the giveaway title:",
        "ask_prize": "🎁 Send me the prize:",
        "ask_winners": "🏆 How many winners?",
        "ask_max": "👥 Maximum entries (0 means open):",
        "ask_duration": "⏳ Duration in minutes (0 means no timer):",
        "saved": "✅ Saved.",
        "bad_number": "❌ That has to be a whole number.",
        "need_title_prize": "⚠️ Set the title and the prize first.",
        "too_many_winners": "⚠️ More winners than the entry cap.",
        "giveaway_sent": "✅ The giveaway is live.",
        "giveaway_send_failed": "⚠️ Saved, but I could not post it in the group: {err}",
        "gv_body": (
            "🎰 <b>{title}</b>\n\n"
            "🎁 Prize: <b>{prize}</b>\n"
            "🏆 Winners: <b>{winners}</b>\n"
            "👥 Entries: <b>{count}</b> / {maxp}\n"
            "⏳ Ends: {end}\n\n"
            "🔐 Fairness proof: <code>{commit_short}</code>\n"
            "The hash is published before the draw, the seed after it.\n\n"
            "Tap Join to enter."
        ),
        "gv_ends_none": "when the admin draws",
        "btn_join": "🎉 Join",
        "btn_remind": "⏰ Remind me",
        "btn_draw": "🎲 Draw now",
        "btn_cancel": "🛑 Cancel",
        "btn_proof": "🔍 Check it yourself",
        "joined": "✅ You are in!",
        "already_joined": "⚠️ You already entered.",
        "full": "😔 This giveaway is full.",
        "closed": "⚠️ This giveaway is over.",
        "not_active": "⚠️ No live giveaway here.",
        "need_channel": "❌ Join the channel first:\n{link}",
        "channel_failed": "⚠️ I could not check your subscription just now. Try again in a moment.",
        "remind_ack": "⏰ Got it, I will ping you before it closes.",
        "remind_set": "⏰ I will remind you before it closes.",
        "drawing": "🎲 Drawing...",
        "no_participants": "😅 Nobody entered.",
        "all_left": "❌ Every participant left the channel.",
        "admin_only": "❌ Admins only.",
        "cancelled": "🛑 Giveaway cancelled.",
        "already_ended": "⚠️ This one has already been drawn.",
        "result_title": "🏆 <b>Result: {title}</b>\n\n",
        "result_line": "{n}. <b>{name}</b>\n",
        "result_footer": "\n🎁 Prize: <b>{prize}</b>\n👥 Entries: <b>{count}</b>\n🔐 Seed: <code>{seed}</code>\n🧾 Participants hash: <code>{phash}</code>",
        "result_excluded": "\n🚫 Removed for leaving the channel: <b>{n}</b>",
        "result_pending": "⏳ Checking who is still in the channel. The result lands in a moment.",
        "stats": "📊 <b>Stats</b>\n\nGiveaways: {total}\nLive now: {active}\nFinished: {ended}\nEntries in the last one: {last}",
        "help_admin": (
            "Commands:\n"
            "/panel control panel (in the group)\n"
            "/stats stats\n"
            "/setchannel @channel the channel people must join\n"
            "/clearchannel drop the subscription rule\n"
            "/lang switch the bot language"
        ),
        "help_user": "Send /start, or message me if you need a hand.",
        "setchannel_ok": "✅ Subscription rule set to {channel}",
        "setchannel_clear": "✅ Subscription rule removed.",
        "setchannel_usage": "Use: /setchannel @channel_name",
        "lang_switched": "✅ Language is now English.",
        "error_generic": "⚠️ Something broke. Try again.",
        "proof_text": "🔍 <b>Fairness proof</b>\n\nHash published before the draw:\n<code>{commit}</code>\n\nSeed after the draw:\n<code>{seed}</code>\n\nParticipants hash:\n<code>{phash}</code>\n\nCheck it yourself: {url}",
        "no_seed_yet": "🔐 Published hash: <code>{commit}</code>\n\nThe seed is published when the draw happens, and then anyone can verify it.",
        "join_hint_private": "Add me as an admin in a group.",
    },
}

LANGS = ("ar", "en")


def t(lang, key, **kwargs):
    """Look up a string, falling back to Arabic and then to the key itself."""
    table = STRINGS.get(lang) or STRINGS["ar"]
    raw = table.get(key)
    if raw is None:
        raw = STRINGS["ar"].get(key, key)
    if kwargs:
        try:
            return raw.format(**kwargs)
        except (KeyError, IndexError):
            return raw
    return raw


def other(lang):
    return "en" if lang == "ar" else "ar"


def normalize(lang):
    lang = (lang or "").strip().lower()[:2]
    return lang if lang in LANGS else "ar"
