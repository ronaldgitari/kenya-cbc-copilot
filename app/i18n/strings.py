"""Kiswahili translations for STATIC interface text -- buttons, labels,
headers, captions written by hand in streamlit_app.py. This is separate from
app/i18n/translate.py, which handles AI-GENERATED content (lesson drafts,
TIMEC answers, mentor remarks) -- see that module's docstring for why those
are two different mechanisms with two different trust levels.

Usage (see streamlit_app.py's `_t` helper): `_t(key, english_text)` returns
`english_text` unchanged when the active language is English, or this file's
translation for `key` when it's Kiswahili -- falling back to `english_text`
itself if a key isn't in SW_STRINGS yet, so a string nobody's translated here
yet never breaks the page, it just stays in English until it's added.

Coverage, deliberately scoped (2026-12-05): every reachable tab's header/
caption, the sidebar nav labels, the Home hero, and the language toggle
itself, plus full widget-level coverage for the two tabs where a trainee
actually converses with the AI (Classroom Simulator, Ask about TIMEC rules).
Practicum Logbook / Unassigned Submissions / Reported Blockers / Blocker
Insights get header+caption only for now -- their own internal widget labels
stay English until a follow-up pass, since this is mostly mentor/admin
read-views rather than trainee-facing AI interaction.
"""

SW_STRINGS: dict[str, str] = {
    # -- sidebar nav + language toggle --
    "nav.home": "Nyumbani",
    "nav.classroom_simulator": "Kiigizo cha Darasa",
    "nav.practicum_logbook": "Kumbukumbu ya Mafunzo kwa Vitendo",
    "nav.timec_rules": "Uliza kuhusu Kanuni za TIMEC",
    "nav.unassigned_submissions": "Mawasilisho Yasiyogawiwa",
    "nav.reported_blockers": "Vikwazo Vilivyoripotiwa",
    "nav.blocker_insights": "Uchambuzi wa Vikwazo",
    "lang.toggle_label": "Lugha",

    # -- Home hero --
    "home.description": (
        "Msaidizi wa Somo la CBC na SBA — endesha hali ya kuigiza darasani, andika na kagua "
        "maingizo ya mafunzo kwa vitendo, au uliza swali lenye uthibitisho kuhusu kanuni za TIMEC "
        "— kila rejeleo hapa huangaliwa dhidi ya hifadhidata halisi ya KICD/SBA/sheria kabla ya "
        "kuonyeshwa."
    ),

    # -- Classroom Simulator (full widget-level coverage) --
    "cs.subheader": "Kiigizo cha Darasa",
    "cs.caption": (
        "Fanya mazoezi ya hali ya kuigiza, kisha upate maoni ya kutafakari (kwa mtindo wa "
        "Kisokrasia) -- si alama kamwe. Haya ni mafunzo ya vitendo yasiyo rasmi, si tathmini "
        "rasmi ya TSC/TTC/DTE. Hali za mfano hapa chini ni mapendekezo ya kielelezo yaliyoandikwa "
        "kwa ajili ya programu hii, si hifadhidata rasmi ya hali zilizothibitishwa."
    ),
    "cs.your_name": "Jina lako",
    "cs.your_role": "Wadhifa wako",
    "cs.set_switch_trainee": "Weka / badilisha mwanafunzi",
    "cs.enter_name_role": "Weka jina na wadhifa wako hapo juu ili kuanza hali.",
    "cs.pick_scenario": "Chagua hali",
    "cs.write_own_scenario": "(andika hali yangu mwenyewe)",
    "cs.scenario_title_label": (
        "Kichwa cha hali (lebo fupi, mfano \"Mwanafunzi aliyenakili kazi ya nyumbani\")"
    ),
    "cs.describe_situation": "Eleza hali (ni nani wanahusika, nini kinachoendelea)",
    "cs.start_scenario": "Anza hali",
    "cs.illustrative_note": "Hali ya mfano ya kielelezo, si hati rasmi.",
    "cs.pick_warn": "Chagua hali au eleza yako mwenyewe kwanza.",
    "cs.scenario_label_prefix": "Hali:",
    "cs.your_response": "Jibu lako, ukiwa kama mwalimu",
    "cs.send": "Tuma",
    "cs.end_scenario": "Maliza hali na upate maoni",
    "cs.reflective_feedback": "Maoni ya Kutafakari",
    "cs.reflective_caption": (
        "Mafunzo ya vitendo yasiyo rasmi -- si tathmini au alama rasmi ya TSC/TTC/DTE."
    ),
    "cs.mentor_remarks_expander": (
        "Maoni ya mshauri (yatakayoonyeshwa ukihifadhi hii kwenye kumbukumbu)"
    ),
    "cs.mentor_remarks_caption": (
        "Maelezo yasiyo rasmi ya ukaguzi wa vitendo, si alama au tathmini rasmi ya TSC/TTC/DTE. Pale "
        "inapohusika kwa dhati, maoni huungwa mkono na rejeleo halisi lililothibitishwa kutoka hifadhidata "
        "ya Kanuni za Udhibiti/Maadili -- hali nyingi hazitakuwa na rejeleo, jambo linalotarajiwa, si pengo."
    ),
    "cs.mentor_remarks_citations_caption": "Rejeleo zilizothibitishwa -- panua ili kusoma kifungu neno kwa neno:",
    "cs.mentor_remarks_no_citations": "Hakuna rejeleo la sheria lililotumika kwa hali hii.",
    "cs.mentor_remarks_unverified_warning": (
        "Rejeleo hapa halikuweza kuthibitishwa hata baada ya jaribio la pili -- lichukulie kama "
        "lisilothibitishwa na ukague tena kabla ya kulitegemea."
    ),
    "cs.mentor_remarks_not_generated": "Haijatengenezwa.",
    "cs.save_to_logbook": "Hifadhi manukuu kwenye kumbukumbu ya mafunzo",
    "cs.saved_to_logbook": "Imehifadhiwa kwenye kumbukumbu yako ya mafunzo (kingizo {entry_id}).",
    "cs.start_new_scenario": "Anza hali mpya",

    # -- Ask about TIMEC rules (full widget-level coverage) --
    "timec.subheader": "Uliza kuhusu Kanuni za TIMEC",
    "timec.caption": (
        "Uliza swali kwa lugha rahisi kuhusu Kanuni za Udhibiti wa Walimu (Code of Regulations "
        "for Teachers), Kanuni za Maadili na Utovu wa Nidhamu (Code of Conduct and Ethics), au "
        "Marekebisho ya 2026. Kila jibu lina uthibitisho kutoka nukuu halisi na huangaliwa kabla "
        "ya kuonyeshwa -- jibu ambalo hifadhidata haiwezi kuthibitisha hurudi kama lisilo na "
        "uthibitisho, kamwe si kubahatisha."
    ),
    "timec.your_question": "Swali lako",
    "timec.your_question_placeholder": "mfano \"Muda wangu wa majaribio ni upi nikiwa kwenye mkataba?\"",
    "timec.ask": "Uliza",
    "timec.grounded_success": "Ina uthibitisho (imepita jaribio la {attempts})",
    "timec.grounded_error": (
        "Sijapata jibu lenye uthibitisho kwa hili katika hifadhidata ya sheria -- jaribu kuuliza "
        "kwa njia tofauti, au huenda hili bado halijashughulikiwa."
    ),
    "timec.no_content_warning": (
        "Hakuna maudhui yanayohusiana na swali hili katika hifadhidata ya sheria -- huenda "
        "halijaafikiwa na CORT, CCE, au Marekebisho ya 2026, au jaribu kuuliza kwa njia tofauti."
    ),
    "timec.citation_check": "Ukaguzi wa Rejeleo",

    # -- other reachable tabs: header + caption only --
    "unassigned.subheader": "Mawasilisho Yasiyogawiwa",
    "unassigned.caption": (
        "Maingizo ya kumbukumbu ya mafunzo kwa vitendo ambayo bado hakuna aliyeyachukua -- foleni "
        "ya ukaguzi wa mshauri. Jina lako hapa huulizwa tofauti na Kumbukumbu ya Mafunzo -> "
        "Mshauri, kwa hivyo ukurasa huu (kama ule mwingine) hubaki tupu hadi liwekwe hapa; "
        "unashirikiana na ukurasa wa Vikwazo Vilivyoripotiwa ulio chini, kwa kuwa vyote viko "
        "katika kundi moja."
    ),
    "reported_blockers.subheader": "Vikwazo Vilivyoripotiwa",
    "reported_blockers.caption": (
        "Ishara za Mchakato wa Holton/CIPP -- vikwazo vya kimazingira ambavyo wanafunzi "
        "wameripoti (idadi kubwa ya darasa, ukosefu wa rasilimali, mzigo wa kazi, n.k.). Ni kwa "
        "kusoma tu; hakuna hatua ya kuchukua moja kwa moja hapa. Inashirikiana lango la jina na "
        "Mawasilisho Yasiyogawiwa hapo juu."
    ),
    "blocker_insights.subheader": "Uchambuzi wa Vikwazo",
    "blocker_insights.caption": (
        "Muhtasari wa vikwazo vyote vilivyoripotiwa, kwa mtazamo wa kiwango cha programu badala "
        "ya kesi moja moja -- hakuna lango la jina, hakuna hatua ya kuchukua hapa, ni mwelekeo tu "
        "miongoni mwa wanafunzi. Angalia Vikwazo Vilivyoripotiwa kwa orodha ghafi ya kila "
        "kingizo ambacho hiki kimejengwa kutoka."
    ),
    "logbook.subheader": "Kumbukumbu ya Mafunzo kwa Vitendo",
    "logbook.caption": (
        "Ukaguzi wa mbali usio wa papo hapo: wanafunzi huwasilisha maelezo, ukaguzi wa mipango ya "
        "somo, na manukuu ya kuigiza; washauri/wahadhiri huandika maoni na kuweka hali ya "
        "ukaguzi. Hakuna kipimo maalum nyuma ya hili -- hali ni alama rahisi tu ya hatua ya "
        "ukaguzi ambayo mshauri huweka baada ya kusoma kingizo."
    ),
}
