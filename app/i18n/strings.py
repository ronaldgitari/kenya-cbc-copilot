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

Coverage (2026-12-05, extended to full depth on every reachable tab): every
reachable tab's own widgets -- headers, captions, buttons, labels, status/
warning/info messages -- plus the sidebar nav, Home hero, and the language
toggle itself.

Deliberately LEFT UNTRANSLATED, by design, not oversight:
  - Blocker categories (the multiselect options in Practicum Logbook's
    "Report a blocker" form, e.g. "Class size", "Missing resources"): these
    values are STORED in the database and later aggregated/charted on the
    Blocker Insights page (category_counts). Translating the options shown
    would mean the stored value itself changes with whichever language was
    active when a trainee submitted the form, silently fragmenting the
    aggregate counts into English and Kiswahili buckets for what's actually
    the same category. Same reasoning as leaving classroom-simulator
    scenario titles/descriptions untranslated (seeded data, not UI chrome).
  - entry_type values (e.g. "general_note", "simulation_transcript") and
    status values (e.g. "submitted", "reviewed", "needs_revision") shown
    inline in a few f-string labels -- these are internal state names rather
    than prose, same reasoning as the blocker categories above.
"""

SW_STRINGS: dict[str, str] = {
    # -- sidebar nav + language toggle --
    "nav.home": "Nyumbani",
    "nav.training_simulator": "Kiigizo cha Mafunzo",
    "nav.practicum_logbook": "Kumbukumbu ya Mafunzo kwa Vitendo",
    "nav.timec_rules": "Uliza kuhusu Kanuni za TIMEC",
    "nav.unassigned_submissions": "Mawasilisho Yasiyogawiwa",
    "nav.reported_blockers": "Vikwazo Vilivyoripotiwa",
    "nav.blocker_insights": "Uchambuzi wa Vikwazo",
    "nav.blockers_insights": "Vikwazo na Uchambuzi",
    "nav.document_intake": "Uwekaji wa Hati",
    "nav.cue_guidelines": "Uliza kuhusu Miongozo ya CUE",
    "nav.create_training_scenario": "Unda Hali ya Mafunzo",
    "lang.toggle_label": "Lugha",

    # -- Session Card + grouped nav (Warm Editorial Workspace trial, 2026-12-14) --
    "session.title": "Kipindi",
    "session.your_name": "Jina lako",
    "session.your_role": "Jukumu lako",
    "session.save": "Hifadhi",
    "session.active_as": "Umeingia kama {name} · {role}",
    "nav.group_learn": "JIFUNZE NA FANYA MAZOEZI",
    "nav.group_facilitate": "WEZESHA NA SIMAMIA",

    # -- Home page redesign (Warm Editorial Workspace trial) --
    "home.greeting": "Habari, {name}",
    "home.quick_actions_header": "Anza haraka",
    "home.action_practice_scenario": "Fanya Mazoezi ya Hali",
    "home.action_practicum_logbook": "Fungua Kumbukumbu ya Mafunzo",
    "home.action_check_rules": "Angalia Kanuni za TIMEC na CUE",
    "home.recent_activity_header": "Hali za Hivi Karibuni na Maendeleo",
    "home.no_recent_activity": "Hakuna shughuli za hivi karibuni bado.",
    "home.my_practicum_summary": "Muhtasari wangu wa Mafunzo kwa Vitendo",
    "home.reported_blockers_rail": "Vikwazo Vilivyoripotiwa",
    "home.sign_in_prompt": "Weka jina lako kwenye kadi ya Kipindi (kushoto) ili kuona maendeleo yako hapa.",

    # -- Home hero --
    "home.description": (
        "Msaidizi wako wa kila siku wa kufundisha — panga masomo ya CBC, fanya mazoezi ya hali za "
        "darasani au kamilisha ukaguzi wa mafunzo alioweka mkufunzi wako, na pata majibu wazi "
        "kuhusu kanuni za TIMEC na za vyuo vikuu. Kila jibu huangaliwa dhidi ya hati rasmi halisi "
        "kabla ya kukuonyeshwa."
    ),

    # -- Classroom Simulator roleplay mode (full widget-level coverage; now
    # nested inside the renamed "Training Simulator" tab -- see ts.* below
    # for the tab-level subheader/caption and the scenario-type dropdown) --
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
    "timec.advanced": "Mipangilio ya Ziada",
    "timec.restrict_instrument": "Zuia kwa hati moja (si lazima)",
    "timec.any_instrument": "(yoyote)",
    "timec.allow_superseded": (
        "Ruhusu kunukuu sheria iliyobadilishwa (kwa swali la kihistoria pekee, mfano \"kanuni ya zamani "
        "ilisema nini kabla ya marekebisho ya 2026?\")"
    ),
    "timec.top_k": "Idadi ya nukuu za kutumia",
    "timec.ask": "Uliza",
    "timec.checking_corpus": "Inaangalia hifadhidata ya sheria...",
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

    # -- Ask about CUE guidelines (full widget-level coverage; mirrors "Ask
    # about TIMEC rules" above). Default instrument is UGR_2014 (current,
    # binding law); UGR_2026 (draft, not yet in force) is opt-in via the
    # "use draft" toggle. --
    "cue.subheader": "Uliza kuhusu Miongozo ya CUE",
    "cue.caption": (
        "Uliza swali kwa lugha rahisi kuhusu Kanuni za Vyuo Vikuu, 2014 (L.N. 76 ya 2014) za Tume "
        "ya Elimu ya Vyuo Vikuu (CUE) -- sheria inayotumika sasa. Kila jibu lina uthibitisho "
        "kutoka nukuu halisi na huangaliwa kabla ya kuonyeshwa -- jibu ambalo kanuni haziwezi "
        "kuthibitisha hurudi kama lisilo na uthibitisho, kamwe si kubahatisha."
    ),
    "cue.your_question": "Swali lako",
    "cue.your_question_placeholder": (
        "mfano \"Ni mahitaji gani ya kuanzisha kampasi mpya ya chuo kikuu?\""
    ),
    "cue.advanced": "Mipangilio ya Ziada",
    "cue.use_draft": (
        "Tumia rasimu ya Kanuni za 2026 badala yake (BADO HAIJAANZA KUTUMIKA -- kwa kuangalia "
        "mabadiliko yanayopendekezwa na rasimu pekee)"
    ),
    "cue.allow_superseded": (
        "Ruhusu kunukuu sheria iliyobadilishwa (kwa swali la kihistoria pekee)"
    ),
    "cue.draft_warning": (
        "⚠️ Inaonyesha rasimu ya Kanuni za Jumla za Vyuo Vikuu, 2026, ambazo bado hazijatangazwa "
        "kwenye Gazeti wala kuanza kutumika. Si sheria inayotumika kwa sasa."
    ),
    "cue.excerpts_to_use": "Idadi ya nukuu za kutumia",
    "cue.ask": "Uliza",
    "cue.grounded_success": "Ina uthibitisho (imepita jaribio la {attempts})",
    "cue.grounded_error": (
        "Sijapata jibu lenye uthibitisho kwa hili katika Kanuni za Vyuo Vikuu -- jaribu kuuliza "
        "kwa njia tofauti, au huenda hili bado halijashughulikiwa."
    ),
    "cue.no_content_warning": (
        "Hakuna maudhui yanayohusiana na swali hili katika {instrument} -- huenda halijaafikiwa "
        "bado, au jaribu kuuliza kwa njia tofauti."
    ),
    "cue.instrument_label_2014": "Kanuni za Vyuo Vikuu, 2014",
    "cue.instrument_label_2026": (
        "rasimu ya Kanuni za Jumla za Vyuo Vikuu, 2026 (bado hazijaanza kutumika)"
    ),
    "cue.citation_check": "Ukaguzi wa Rejeleo",

    # -- Training Simulator tab shell + "Assigned scenario" mode (added
    # 2026-12-14; the "Classroom simulator" mode nested inside the same tab
    # keeps using the cs.* keys above) --
    "ts.subheader": "Kiigizo cha Mafunzo",
    "ts.caption": (
        "Fanya mazoezi ya hali ya kuigiza kwa maoni ya kutafakari, au fanya hali aliyokupa "
        "mkufunzi wako kabla ya tukio la mafunzo. Kila swali na maoni ya hali ulizopewa huwa na "
        "uthibitisho kutoka hifadhidata halisi na huangaliwa kabla ya kuonyeshwa; hali ya kuigiza "
        "darasani inabaki mafunzo ya vitendo yasiyo rasmi, si alama kamwe."
    ),
    "ts.scenario_type_label": "Hali",
    "ts.scenario_type_classroom": "Kiigizo cha darasa",
    "ts.scenario_type_assigned": "Hali uliyopewa",
    "ts.no_assigned_scenarios": "Hujapewa hali yoyote bado.",
    "ts.status_pending": "Inasubiri",
    "ts.status_in_progress": "Inaendelea",
    "ts.status_completed": "Imekamilika",
    "ts.status_overdue": "Imechelewa",
    "ts.view_details": "Ona maelezo",
    "ts.posted_label": "Ilitumwa",
    "ts.due_label": "Mwisho wake",
    "ts.overdue_tooltip": "Imechelewa",
    "ts.close_review": "Funga",
    "ts.already_completed": "Umekamilisha hali hii. Hongera!",
    "ts.start_continue": "Anza / endelea",
    "ts.question_label": "Swali la {n} kati ya {total}",
    "ts.feedback_header": "Maoni ya Kufundisha Yaliyothibitishwa",
    "ts.prompt_header": "Swali la Hali",
    "ts.feedback_unverified_warning": (
        "Rejeleo hapa halikuweza kuthibitishwa hata baada ya jaribio la pili -- lichukulie kama "
        "lisilothibitishwa na ukague tena kabla ya kulitegemea."
    ),
    "ts.verified_citations_caption": "Rejeleo zilizothibitishwa -- panua ili kusoma kifungu neno kwa neno:",
    "ts.scenario_complete": "Hali imekamilika -- hongera!",
    "ts.done": "Nimemaliza",
    "ts.next_question": "Swali linalofuata",
    "ts.your_answer": "Jibu lako",
    "ts.submit_answer": "Tuma jibu",
    "ts.review_results": "Kagua matokeo yako",
    "ts.review_not_started": "Bado haijaanza.",
    "ts.review_question_unanswered": "Bado halijajibiwa.",
    "ts.summary_header": "Muhtasari wa utendaji na maeneo ya kuboresha",

    # -- Create Training Scenario (trainer-facing authoring tab, added
    # 2026-12-14) --
    "tsa.subheader": "Unda Hali ya Mafunzo",
    "tsa.caption": (
        "Tengeneza hali yenye uthibitisho kutoka hifadhidata halisi kisha uipeleke kwa washiriki "
        "kabla ya tukio la mafunzo. Kila swali linaloulizwa na msaidizi hutoka tu kwenye hati "
        "ulizochagua hapa chini, na huangaliwa dhidi ya hifadhidata halisi kabla ya kuonyeshwa -- "
        "kamwe halitungwi."
    ),
    "tsa.your_name": "Jina lako (mkufunzi)",
    "tsa.set_trainer": "Weka mkufunzi",
    "tsa.enter_name": "Weka jina lako hapo juu ili kuunda au kukagua hali.",
    "tsa.new_scenario_header": "Hali mpya",
    "tsa.scenario_title": "Kichwa cha hali / lengo la mafunzo",
    "tsa.description_goal": "Maelezo na lengo (hali hii inapaswa kutathmini nini, na kwa nini)",
    "tsa.not_in_force_flag": "RASIMU, BADO HAIJAANZA KUTUMIKA",
    "tsa.kb_scope": "Wigo wa hifadhidata (hati gani ulizoziweka zinazotumika kwa hali hii)",
    "tsa.num_questions": "Idadi ya maswali",
    "tsa.due_date": "Tarehe ya mwisho",
    "tsa.push_to": "Peleka kwa",
    "tsa.create_and_push": "Unda na upeleke",
    "tsa.title_desc_warn": "Weka kichwa cha hali na maelezo/lengo kwanza.",
    "tsa.kb_scope_warn": "Chagua angalau hati moja ya hifadhidata kuwianisha hali hii.",
    "tsa.push_to_warn": "Chagua angalau mshiriki mmoja wa kupeleka hali hii kwake.",
    "tsa.created_success": "Hali imeundwa na kupelekwa kwa washiriki {n}.",
    "tsa.your_scenarios_header": "Hali ulizounda",
    "tsa.no_scenarios_yet": "Hujaunda hali yoyote bado.",
    "tsa.not_pushed_yet": "Bado haijapelekwa kwa mtu yeyote.",
    "tsa.scenario_summary": (
        "Mwisho wake {due} · Maswali {n} · imekamilishwa na washiriki {completed}/{assigned}"
    ),

    # -- Document Intake (full widget-level coverage) --
    "intake.subheader": "Uwekaji wa Hati",
    "intake.caption": (
        "Pakia chanzo kipya cha maarifa. Wakala huangalia kama hati ina safu halisi ya maandishi "
        "na, ikiwa ndivyo, hupendekeza bomba la uwekaji linalolingana nayo -- hakuna kinachoandikwa "
        "kwenye hifadhidata hadi uthibitishe (au kurekebisha) pendekezo hilo. Hati iliyopigwa picha "
        "(scanned), au ambayo wakala hawezi kuainisha, huenda kwenye 'Inahitaji ukaguzi' badala ya "
        "kubahatisha."
    ),
    "intake.upload_label": "PDF ya kuweka",
    "intake.description_label": "Hati hii ni nini?",
    "intake.description_placeholder": "mfano \"Rasimu ya Kanuni za Jumla za Vyuo Vikuu za CUE, 2026\"",
    "intake.submit": "Pakia na uainishe",
    "intake.no_file": "Chagua PDF kwanza.",
    "intake.no_description": "Ongeza maelezo mafupi kwanza.",
    "intake.classifying": "Inasoma hati na kuangalia ni nini...",
    "intake.uploaded": "Imepakiwa na kuainishwa -- tazama hapa chini.",
    "intake.flag_ocr": "Hati iliyopigwa picha -- hakuna safu ya maandishi inayosomeka",
    "intake.flag_unrecognized": "Haiendani na aina yoyote inayojulikana ya hati",
    "intake.flag_low_confidence": "Imeainishwa, lakini bila uhakika wa kutosha",
    "intake.flag_new_instrument": (
        "Hati mpya ya kisheria/kikanuni -- inahitaji kiongozaji maalum kilichoandikwa kwa mkono "
        "kabla ya kuwekwa"
    ),
    "intake.ready_header": "Tayari kuwekwa ({count})",
    "intake.ready_none": "Hakuna kinachosubiri uthibitisho.",
    "intake.learning_area": "Eneo la masomo / somo",
    "intake.grade": "Daraja",
    "intake.confirm_ingest": "Thibitisha na uweke",
    "intake.ingesting": "Inaendesha hati ya uwekaji...",
    "intake.ingest_success": "Imewekwa.",
    "intake.ingest_failed": "Hati ya uwekaji imeshindwa -- tazama matokeo hapo juu.",
    "intake.review_header": "Inahitaji ukaguzi ({count})",
    "intake.review_none": "Hakuna kilichowekwa alama.",
    "intake.approve_manual": "Idhinisha (inahitaji ujenzi wa mkono)",
    "intake.reject": "Kataa",
    "intake.manual_header": "Imeidhinishwa, inasubiri ujenzi wa mkono ({count})",
    "intake.history_header": "Historia",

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

    # -- shared, reused across several pages --
    "common.your_name": "Jina lako",
    "common.your_role": "Wadhifa wako",
    "common.uncategorized": "Haijaainishwa",
    "common.post": "Tuma",
    "common.add_comment": "Ongeza maoni",
    "common.view_transcript": "Tazama manukuu",

    # -- Ask about TIMEC rules: Advanced section --
    "timec.advanced": "Mipangilio ya Ziada",
    "timec.restrict_instrument": "Punguza kwa hati moja (si lazima)",
    "timec.allow_superseded": (
        "Ruhusu kunukuu sheria iliyobadilishwa (kwa swali la kihistoria tu, mfano \"sheria ya "
        "zamani ilisemaje kabla ya marekebisho ya 2026?\")"
    ),
    "timec.excerpts_to_use": "Idadi ya nukuu za sheria zitakazotumika",

    # -- shared citation-clause rendering (_render_citation_clauses) --
    "citation.could_not_look_up": "⚠️ `{code}` -- haikuweza kutafutwa (huenda iliondolewa kwenye hifadhidata).",
    "citation.superseded_replaced_by": "IMEBADILISHWA, imebadilishwa na {code}",
    "citation.superseded": "IMEBADILISHWA",
    "citation.partial_amendment": "MAREKEBISHO YA SEHEMU -- si maandishi kamili ya kanuni inayohusika",

    # -- shared simulation-transcript rendering (_render_simulation_transcript) --
    "shared.reflective_feedback_trainee": "Maoni ya kutafakari (kwa mwanafunzi)",
    "shared.mentor_remarks_header": "Maoni ya mshauri",
    "shared.mentor_remarks_short_caption": (
        "Maelezo yasiyo rasmi ya ukaguzi wa vitendo, si alama au tathmini rasmi ya TSC/TTC/DTE. "
        "Rejeleo, zinapokuwepo, huthibitishwa dhidi ya hifadhidata halisi ya Kanuni za "
        "Udhibiti/Maadili."
    ),
    "shared.citation_unverified_short": (
        "Rejeleo hapa halikuweza kuthibitishwa hata baada ya jaribio la pili -- lichukulie kama "
        "lisilothibitishwa."
    ),

    # -- Unassigned Submissions --
    "gate.view_queue": "Tazama foleni",
    "unassigned.enter_name": "Weka jina lako hapo juu ili kuona mawasilisho yasiyogawiwa.",
    "unassigned.count_header": "Mawasilisho yasiyogawiwa ({count})",
    "unassigned.none": "Hakuna mawasilisho yasiyogawiwa.",
    "unassigned.overdue_tag": "IMECHELEWA",
    "unassigned.submitted_by": "Iliwasilishwa na {name} ({role}) tarehe {date}",
    "unassigned.assign_to_me": "Nipe mimi",

    # -- Reported Blockers --
    "reported_blockers.enter_name": "Weka jina lako hapo juu ili kuona vikwazo vilivyoripotiwa.",
    "reported_blockers.count_header": "Vikwazo vilivyoripotiwa ({count})",
    "reported_blockers.none": "Hakuna kikwazo kilichoripotiwa bado.",

    # -- Blocker Insights --
    "blocker_insights.none": "Hakuna kikwazo kilichoripotiwa bado -- hakuna cha kuchambua.",
    "blocker_insights.total_metric": "Jumla ya vikwazo vilivyoripotiwa",
    "blocker_insights.unique_trainees_metric": "Wanafunzi waliotoa ripoti angalau moja",
    "blocker_insights.by_category": "Kwa jamii",
    "blocker_insights.by_category_caption": (
        "Kikwazo kimoja kinaweza kuwa na jamii zaidi ya moja, kwa hivyo jumla hii inaweza kuzidi "
        "jumla kuu."
    ),
    "blocker_insights.by_role": "Kwa wadhifa wa mwanafunzi",
    "blocker_insights.over_time": "Ripoti kwa Wakati",
    "blocker_insights.top_reporters": "Wanafunzi Waliotoa Ripoti Nyingi Zaidi",
    "blocker_insights.table_trainee_col": "Mwanafunzi",
    "blocker_insights.table_reports_col": "Ripoti",

    # -- Blockers & Insights merged page (Warm Editorial Workspace trial, 2026-12-14) --
    "blockers_insights.subheader": "Vikwazo na Uchambuzi",
    "blockers_insights.caption": (
        "Ishara za Holton/CIPP za Mchakato -- vikwazo vya kimazingira ambavyo wanafunzi wameripoti "
        "(idadi ya wanafunzi darasani, rasilimali zinazokosekana, mzigo wa kazi, n.k.), kama mchoro "
        "wa jumla na kama orodha ya kila ripoti."
    ),
    "blockers_insights.none": "Hakuna vikwazo vilivyoripotiwa bado.",
    "blockers_insights.total_metric": "Jumla ya Vikwazo",
    "blockers_insights.unique_trainees_metric": "Wanafunzi Waliotoa Ripoti",
    "blockers_insights.top_theme_metric": "Mada Kuu",
    "blockers_insights.by_category": "Kwa aina",
    "blockers_insights.by_category_caption": (
        "Kikwazo kimoja kinaweza kuwa na aina zaidi ya moja, hivyo jumla inaweza kuzidi idadi ya jumla."
    ),
    "blockers_insights.feed_header": "Orodha ya Vikwazo vya Wanafunzi",
    "blockers_insights.search_placeholder": "Tafuta vikwazo kwa jina la mwanafunzi au maandishi",
    "blockers_insights.filter_category": "Chuja kwa aina",

    # -- Practicum Logbook --
    "logbook.i_am_a": "Mimi ni...",
    "logbook.role_trainee": "Mwanafunzi",
    "logbook.role_mentor": "Mshauri",
    "logbook.role_admin": "Msimamizi",
    "logbook.view_my_logbook": "Tazama kumbukumbu yangu",
    "logbook.enter_name_role": "Weka jina na wadhifa wako hapo juu ili kuona kumbukumbu yako.",
    "logbook.add_general_note_expander": "Ongeza dokezo la jumla",
    "logbook.title_label": "Kichwa",
    "logbook.note_label": "Dokezo",
    "logbook.add_note_button": "Ongeza dokezo",
    "logbook.note_added": "Dokezo limeongezwa.",
    "logbook.report_blocker_expander": (
        "Ripoti kikwazo (idadi kubwa ya darasa, ukosefu wa rasilimali, mzigo wa kazi, n.k.)"
    ),
    "logbook.report_blocker_caption": (
        "Ishara ya Mchakato wa Holton/CIPP: chochote kinachozuia kutumia ulichojifunza. Hii ni "
        "tofauti na kingizo cha kumbukumbu -- hakikaguliwi wala kuchukuliwa hatua kama kingizo, "
        "lakini washauri na wasimamizi wa programu wanaweza kukiona (chini ya Vikwazo "
        "Vilivyoripotiwa / Uchambuzi wa Vikwazo) ili mielekeo miongoni mwa wanafunzi ionekane na "
        "ifuatiliwe."
    ),
    "logbook.category_optional": "Jamii (si lazima)",
    "logbook.blocker_text_label": "Ni nini kinachokuzuia?",
    "logbook.report_blocker_button": "Ripoti kikwazo",
    "logbook.blocker_not_recorded": "Kikwazo hakikuhifadhiwa ({exc}).",
    "logbook.blocker_reported_toast": "Kikwazo kimeripotiwa -- asante.",
    "logbook.pending_review": "Inasubiri Ukaguzi",
    "logbook.nothing_pending": "Hakuna kinachosubiri.",
    "logbook.reviewed": "Zilizokaguliwa",
    "logbook.nothing_reviewed_yet": "Hakuna kilichokaguliwa bado.",
    "logbook.view_my_queue": "Tazama foleni yangu",
    "logbook.enter_name_queue": "Weka jina lako hapo juu ili kuona foleni ya ukaguzi.",
    "logbook.assigned_header": "Maingizo Uliyopewa (yanasubiri ukaguzi wako)",
    "logbook.nothing_assigned": "Hakuna ulichopewa bado.",
    "logbook.mark_reviewed": "Weka kama Imekaguliwa",
    "logbook.needs_revision": "Inahitaji Marekebisho",
    "logbook.review_signal_warning": (
        "Ukaguzi umehifadhiwa, lakini ishara ya tathmini haikurekodiwa ({exc}). Si tatizo kwa "
        "ukaguzi wenyewe."
    ),
    "logbook.recent_activity_header": "Shughuli za Hivi Karibuni (ukaguzi wako 10 wa mwisho)",
    "logbook.recent_activity_caption": (
        "Historia ya kusoma tu -- ukishaweka kingizo kama kimekaguliwa au kinahitaji marekebisho, "
        "huhamia hapa badala ya kubaki kwenye foleni inayoendelea hapo juu. Hakuna kinachofutwa; "
        "rekodi kamili inabaki kupatikana chini ya Msimamizi."
    ),
    "logbook.view_audit_log_button": "Tazama Rekodi Kamili",
    "logbook.enter_name_audit": "Weka jina lako hapo juu ili kuona kumbukumbu kamili ya mafunzo.",
    "logbook.admin_caption": (
        "Mtazamo kamili, usiochujwa wa kila mwanafunzi na mshauri -- kwa usimamizi wa programu, "
        "si ukaguzi wa kila siku. Washauri huona ukaguzi wao 10 wa mwisho hapo juu badala yake; "
        "hii ndiyo rekodi kamili nyuma ya hiyo."
    ),
    "logbook.all_pending_header": "Zote Zinazosubiri ({count})",
    "logbook.nothing_pending_programme": "Hakuna kinachosubiri katika programu nzima.",
    "logbook.all_committed_header": "Zote Zilizokamilika ({count})",
    "logbook.nothing_committed_programme": "Hakuna kilichokamilika katika programu nzima bado.",
    "logbook.submitted_on": "Iliwasilishwa {date}",
}
