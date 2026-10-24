import {
  createContext, useCallback, useContext, useEffect, useMemo, useState, ReactNode,
} from 'react';

/**
 * UI language. The site is English-only since the 2026-10 redesign: the
 * language toggle is gone and every visitor gets EN, whatever an older visit
 * stored under rpforge_lang. The BG dictionary stays so it can come back
 * without re-translating. Bulgarian *requests* are still understood — that is
 * the backend's job (bg_translate.py), not the UI's.
 *
 * This translates *chrome* only — labels, buttons, errors, empty states. It
 * deliberately does not touch anything the models produce: a Bulgarian request
 * still yields an English ScriptForge prompt and English Lua with English
 * comments (see backend/bg_translate.py for why).
 */
export type Lang = 'en' | 'bg';

const STORAGE_KEY = 'rpforge_lang';

type Dict = Record<string, string>;

const EN: Dict = {
  // ── nav / chrome
  'nav.home': 'Home',
  'nav.pricing': 'Pricing',
  'nav.scriptforge': 'ScriptForge',
  'nav.dashboard': 'Dashboard',
  'nav.admin': 'Admin',
  'nav.login': 'Log In',
  'nav.logout': 'Log Out',
  'nav.signup': 'Sign Up',
  'nav.openMenu': 'Open menu',
  'nav.closeMenu': 'Close menu',
  'nav.language': 'Language',

  // ── common
  'common.credits': 'credits',
  'common.credit': 'credit',
  'common.topUp': 'Top up →',
  'credits.trial': '{n} trial credits, expire {date}',
  'credits.trialOne': '1 trial credit, expires {date}',
  'credits.trialShort': '+{n} trial',
  'credits.trialStandardOnly': 'Trial credits work for Standard only.',
  'common.loading': 'Loading…',
  'common.close': 'Close',
  'common.buyCredits': 'Buy Credits →',
  'common.showMore': 'Show more',

  // ── Home (the rest of the page is English-only for now)
  'home.hero.subtitle':
    'Describe a script in plain English. Get a working QBCore, ESX or Qbox resource — validated and ready to deploy.',
  'home.hero.note': '1 free credit after email verification: a Standard build, a single-file conversion or a small fix · No subscription needed · Pack credits never expire',
  'home.feature.script.desc':
    'Generate complete Lua scripts for ESX, QBCore, Qbox or Standalone with custom features from a plain-English description.',
  'home.feature.convert.desc':
    'Paste any FiveM script and convert it between ESX, QBCore, Qbox and Standalone automatically — no manual rewriting.',

  // ── Pricing (Home's pricing preview uses these too)
  'pricing.bestValue': 'BEST VALUE',
  'pricing.getCredits': 'Get {n} Credits',
  'pricing.faq.trial.q': 'Is there a free trial?',
  'pricing.faq.trial.a':
    "You get 1 free credit when you verify your email — enough for one Standard build, one single-file conversion or one small fix. A whole-resource conversion costs more; the table above has every price. After that you buy a pack, or a monthly plan if you'd rather get credits every month.",
  // Shown after the answer only while bonus slots remain (lib/launchBonus.ts).
  'pricing.faq.trial.bonus': 'The first customers also get bonus credits on their first payment, for a pack or a monthly plan.',

  // ── ScriptForge

  // ── ScriptForge chat
  'chat.new': 'New chat',
  'chat.today': 'Today',
  'chat.yesterday': 'Yesterday',
  'chat.earlier': 'Earlier',
  'chat.rename': 'Rename',
  'chat.delete': 'Delete',
  'chat.confirmDelete': 'Delete?',
  'chat.sidebar.open': 'Chats',
  'chat.empty.title': 'What are we building?',
  'chat.empty.body': 'Describe a FiveM script. You get a free plan first, then build it when it looks right.',
  'chat.example.1': 'Drug lab with 3 stations and police alerts',
  'chat.example.2': 'Mechanic job with an NUI repair menu',
  'chat.example.3': 'Bank heist with a hacking minigame',
  'chat.example.4': 'Player-owned shops with stock management',
  'chat.placeholder': 'Describe your script or ask for a change…',
  'chat.placeholderCode': 'Optional note about the conversion…',
  'chat.send': 'Send',
  'chat.attachZip': 'Upload .zip',
  'chat.pasteCode': 'Paste code',
  'chat.pastePlaceholder': '-- paste your Lua here',
  'chat.pastedCode': 'Pasted code',
  'chat.removeCode': 'Remove code',
  'chat.filesAttached': 'files attached',
  'chat.from': 'From',
  'chat.framework': 'Framework',
  'chat.model': 'Model',
  'chat.convertTo': 'Convert to',
  'chat.build': 'Build script',
  'chat.rebuild': 'Update script',
  'chat.planning': 'Planning…',
  'chat.building': 'Building your script…',
  'chat.converting': 'Converting…',
  'chat.writingFile': 'Writing',
  'chat.stayOnPage': 'You can keep using the site while this runs. Closing the tab while the code is still being written cancels it — nothing is charged then; once it is written, the checks finish on the server and the result is saved in this chat.',
  'chat.planFree': 'Plans are free. You only pay when you build or convert.',
  'chat.connectionLost': 'Connection lost — no credits were charged.',
  'chat.signIn.title': 'Sign in to start building',
  'chat.signIn.body': 'ScriptForge chats are saved to your account.',
  'chat.signIn.cta': 'Sign in',
  'chat.copy': 'Copy',
  'chat.copied': 'Copied!',
  'chat.copyFailed': "Couldn't copy — select the code and copy it manually.",
  'chat.download': 'Download',
  'chat.downloadZip': 'Download .zip',
  'chat.filesTitle': 'Your resource',
  'verify.title': 'Automated checks',
  'verify.clean': 'No issues found',
  'verify.details': 'Details',
  'verify.hide': 'Hide',
  'verify.chip': '{n} {sev}',
  'verify.sev.critical': 'critical',
  'verify.sev.high': 'high',
  'verify.sev.medium': 'medium',
  'verify.sev.low': 'low',
  'verify.status.passed': 'passed',
  'verify.status.failed': 'issues',
  'verify.status.warn': 'warnings',
  'verify.status.skipped': 'skipped',
  'verify.stage.validation': 'Static validation',
  'verify.stage.lint': 'Lint',
  'verify.stage.security': 'Security rules',
  'verify.stage.nui': 'NUI wiring',
  'verify.stage.manifest': 'Manifest & framework',
  'verify.stage.boot': 'FXServer boot',
  'verify.fix': 'Fix:',
  'verify.source': 'Source',
  'verify.more': '{n} more finding(s), mostly low-severity lint — see the README.',
  'verify.retried': 'The first draft was sent back once for automatic correction.',
  'verify.disclaimer': 'Automated static checks catch known FiveM mistakes; they do not prove a script is secure. Review the findings before going live.',
  'chat.noCodeFiles': 'No supported code files found in that zip.',
  'chat.sameFramework': 'Pick a different target framework than the one the code is written for.',
  'chat.tooLarge': 'That code is too large to convert in one go (max 250,000 characters).',
  'chat.stillRunning': 'Still building — this started earlier and will appear here when it finishes.',
  'chat.buildFresh': 'Build from scratch instead',
  'chat.planFramework': 'This plan is written for {fw}. Switch the framework to {fw} to build it, or ask for the change to update the plan — plans are free.',
  'chat.useFramework': 'Use {fw}',
  'chat.useTier': 'Switch to {tier}',
  'chat.fromPick': 'Pick…',
  'chat.pickFrom': 'Pick the framework the code is written for.',
  'chat.needsCredits': 'This needs {required} credits — you have {balance}.',
  'upgrade.title': 'Out of credits',
  'upgrade.titleShort': 'Not enough credits',
  'upgrade.needs': 'This costs {required} — you have {balance} left.',
  'upgrade.needsTrial': 'This costs {required} — you have {balance} and {trial}.',
  'upgrade.trialOne': '1 trial credit',
  'upgrade.trialMany': '{n} trial credits',
  'upgrade.oneBucket': 'One charge is paid whole from your paid or your trial credits, never from both together.',
  'upgrade.noExpiry': 'Pack credits never expire. Grab a pack and keep building.',
  'upgrade.later': 'Later',

  // ── Dashboard
  'dash.title': 'Dashboard',
  'dash.stat.credits': 'Credits',
  'dash.stat.generated': 'Generated',
  'dash.stat.account': 'This Account',
  'dash.stat.cost': 'Cost',
  'dash.stat.costValue': '1–8 credits / gen',
  'dash.balance.title': 'Credit Balance',
  'dash.balance.note':
    'Standard: 1 credit · Advanced: 4 credits · RPForge 2.0: 8 credits · pack credits never expire · failed generations are free',
  'dash.recent': 'Recent Generations',
  'dash.loadFailed': "Couldn't load more — try again.",
  'dash.empty': 'No generations yet.',
  'dash.empty.cta': 'Start Generating →',
  'dash.loading': 'Loading history…',
  'dash.newGeneration': 'New Generation →',
  'dash.export.txt': 'Export All TXT',
  'dash.export.json': 'Export All JSON',

  // ── Script rating (under every built/converted resource)
  'feedback.prompt': 'Did this script work for you?',
  'feedback.up': 'Yes, it works',
  'feedback.down': 'No, something is wrong',
  'feedback.ranQuestion': 'Did it run on your server?',
  'feedback.ran.yes': 'Yes',
  'feedback.ran.no': 'No',
  'feedback.ran.not_tried': "Haven't tried yet",
  'feedback.commentUp': 'Anything we could do better? (optional)',
  'feedback.commentDown': 'What went wrong? Errors, missing features… (optional)',
  'feedback.send': 'Send feedback',
  'feedback.thanks': 'Thanks for the feedback!',
  'feedback.edit': 'Edit',
  'feedback.saveFailed': "Couldn't save your feedback. Try again.",

  // ── Product survey (/feedback, from the email link)
  'survey.title': 'How is RP Forge working for you?',
  'survey.intro':
    'Two quick questions, plus a couple of optional ones. It takes about a minute and helps us decide what to fix next.',
  'survey.usefulness': 'How useful has RP Forge been for you?',
  'survey.usefulness.low': 'Not useful',
  'survey.usefulness.high': 'Very useful',
  'survey.purchase': 'Have you bought credits?',
  'survey.purchase.bought': 'Yes, I bought a pack',
  'survey.purchase.plan_to': 'Not yet, but I plan to',
  'survey.purchase.no': "No, and I don't plan to right now",
  'survey.blocker': "What's holding you back the most?",
  'survey.blocker.price': 'The price',
  'survey.blocker.script_quality': "The scripts don't work well enough",
  'survey.blocker.not_needed': "I don't need more scripts right now",
  'survey.blocker.missing_feature': 'A feature I need is missing',
  'survey.blocker.other': 'Something else',
  'survey.improve': "What's one thing we should improve? (optional)",
  'survey.charsLeft': '{n} characters left',
  'survey.submit': 'Send answers',
  'survey.thanks.title': 'Thank you!',
  'survey.thanks.body': 'Your answers go straight to the team building RP Forge.',
  'survey.answered': "You've already answered this survey — thank you!",
  'survey.expired': 'This survey link has expired.',
  'survey.invalid': "This survey link isn't valid. Check that you copied the whole link from the email.",
  'survey.error': "Couldn't reach the server. Try again in a moment.",
  'survey.retry': 'Try again',
  'survey.backHome': 'Go to RP Forge',

  // ── auth
  'auth.login': 'Log In',
  'auth.register': 'Create Account',
  'auth.email': 'Email',
  'auth.password': 'Password',
  'auth.forgot': 'Forgot password?',
  'auth.forgotTitle': 'Reset your password',
  'auth.forgotSubtitle': "Enter your email and we'll send a reset link.",
  'auth.sendResetLink': 'Send reset link',
  'auth.resetSent': 'If that email is registered, a reset link is on its way.',
  'auth.backToLogin': 'Back to log in',
  'auth.newPassword': 'New password',
  'auth.confirmPassword': 'Confirm password',
  'auth.resetTitle': 'Choose a new password',
  'auth.passwordsMismatch': 'Passwords do not match',
  'auth.resetDone': 'Password updated. Please log in with your new password.',
  'auth.resetInvalid': 'This reset link is invalid or has expired.',
  'auth.or': 'or',
  'auth.loginSubtitle': 'Welcome back to RP Forge',
  'auth.registerSubtitle': 'Create your account to buy credits',
  'auth.welcomeBack': 'Welcome back!',
  'auth.welcomeCreated': 'Welcome to RP Forge!',
  'auth.googleWelcome': 'Signed in with Google.',
  'auth.showPassword': 'Show password',
  'auth.hidePassword': 'Hide password',
  'auth.wakingServer': 'Waking the server up — the first request after a quiet spell can take up to 30 seconds.',
  'auth.pw.hint': 'At least 8 characters, with a letter and a number.',
  'auth.pw.tooWeak': 'Choose a stronger password.',
  'auth.pw.weak': 'Weak password',
  'auth.pw.fair': 'Fair password',
  'auth.pw.strong': 'Strong password',
  'auth.pw.length': 'At least 8 characters',
  'auth.pw.letter': 'Contains a letter',
  'auth.pw.number': 'Contains a number',
  'auth.err.invalidCredentials': 'Invalid email or password.',
  'auth.err.emailTaken': 'That email is already registered. Log in instead.',
  'auth.err.pwTooShort': 'Password must be at least 8 characters.',
  'auth.err.pwNeedsLetter': 'Password must contain a letter.',
  'auth.err.pwNeedsNumber': 'Password must contain a number.',
  'auth.err.invalidEmail': 'Enter a valid email address.',
  'auth.err.disposableEmail': 'Disposable email addresses are not allowed.',

  // ── errors
  'err.generic': 'Something went wrong. Please try again.',
};

const BG: Dict = {
  'nav.home': 'Начало',
  'nav.pricing': 'Цени',
  'nav.scriptforge': 'ScriptForge',
  'nav.dashboard': 'Табло',
  'nav.admin': 'Админ',
  'nav.login': 'Вход',
  'nav.logout': 'Изход',
  'nav.signup': 'Регистрация',
  'nav.openMenu': 'Отвори менюто',
  'nav.closeMenu': 'Затвори менюто',
  'nav.language': 'Език',

  'common.credits': 'кредита',
  'common.credit': 'кредит',
  'common.topUp': 'Зареди →',
  'credits.trial': '{n} пробни кредита, изтичат {date}',
  'credits.trialOne': '1 пробен кредит, изтича {date}',
  'credits.trialShort': '+{n} пробни',
  'credits.trialStandardOnly': 'Пробните кредити важат само за Standard.',
  'common.loading': 'Зарежда…',
  'common.close': 'Затвори',
  'common.buyCredits': 'Купи кредити →',
  'common.showMore': 'Покажи още',

  'home.hero.subtitle':
    'Опиши скрипт с обикновени думи. Получаваш работещ QBCore, ESX или Qbox ресурс — валидиран и готов за сървъра.',
  'home.hero.note': '1 безплатен кредит след потвърждение на имейла: Standard генерация, конвертиране на един файл или малка поправка · Не е нужен абонамент · Кредитите от пакети не изтичат',
  'home.feature.script.desc':
    'Генерирай пълни Lua скриптове за ESX, QBCore, Qbox или Standalone с функциите, които ти трябват — от описание с обикновени думи.',
  'home.feature.convert.desc':
    'Постави който и да е FiveM скрипт и го конвертирай между ESX, QBCore, Qbox и Standalone автоматично — без ръчно пренаписване.',

  'pricing.bestValue': 'НАЙ-ИЗГОДЕН',
  'pricing.getCredits': 'Вземи {n} кредита',
  'pricing.faq.trial.q': 'Има ли безплатен пробен период?',
  'pricing.faq.trial.a':
    'Получаваш 1 безплатен кредит, когато потвърдиш имейла си — стига за една Standard генерация, конвертиране на един файл или малка поправка. Конвертирането на цял ресурс струва повече; таблицата по-горе има всяка цена. След това купуваш пакет или месечен план, ако предпочиташ кредити всеки месец.',
  'pricing.faq.trial.bonus': 'Първите клиенти получават и бонус кредити при първото си плащане — за пакет или месечен план.',

  // ── ScriptForge чат
  'chat.new': 'Нов чат',
  'chat.today': 'Днес',
  'chat.yesterday': 'Вчера',
  'chat.earlier': 'По-рано',
  'chat.rename': 'Преименувай',
  'chat.delete': 'Изтрий',
  'chat.confirmDelete': 'Изтриване?',
  'chat.sidebar.open': 'Чатове',
  'chat.empty.title': 'Какво ще създаваме?',
  'chat.empty.body': 'Опиши FiveM скрипт. Първо получаваш безплатен план, после го създаваш, когато изглежда добре.',
  'chat.example.1': 'Лаборатория за дрога с 3 станции и полицейски сигнал',
  'chat.example.2': 'Работа за механик с NUI меню за ремонт',
  'chat.example.3': 'Банков обир с мини игра за хакване',
  'chat.example.4': 'Магазини на играчи с управление на наличности',
  'chat.placeholder': 'Опиши скрипта си или поискай промяна…',
  'chat.placeholderCode': 'Бележка към конвертирането (по желание)…',
  'chat.send': 'Изпрати',
  'chat.attachZip': 'Качи .zip',
  'chat.pasteCode': 'Постави код',
  'chat.pastePlaceholder': '-- постави своя Lua код тук',
  'chat.pastedCode': 'Поставен код',
  'chat.removeCode': 'Премахни кода',
  'chat.filesAttached': 'прикачени файла',
  'chat.from': 'От',
  'chat.framework': 'Framework',
  'chat.model': 'Модел',
  'chat.convertTo': 'Конвертирай към',
  'chat.build': 'Създай скрипта',
  'chat.rebuild': 'Обнови скрипта',
  'chat.planning': 'Планиране…',
  'chat.building': 'Създавам скрипта…',
  'chat.converting': 'Конвертирам…',
  'chat.writingFile': 'Пиша',
  'chat.stayOnPage': 'Можеш да ползваш сайта, докато това върви. Ако затвориш таба, докато кодът още се пише, то спира и нищо не се таксува; след като е написан, проверките завършват на сървъра и резултатът се запазва в този чат.',
  'chat.planFree': 'Плановете са безплатни. Плащаш само когато създаваш или конвертираш.',
  'chat.connectionLost': 'Връзката прекъсна — не са таксувани кредити.',
  'chat.signIn.title': 'Влез, за да започнеш',
  'chat.signIn.body': 'Чатовете в ScriptForge се пазят в профила ти.',
  'chat.signIn.cta': 'Вход',
  'chat.copy': 'Копирай',
  'chat.copied': 'Копирано!',
  'chat.copyFailed': 'Не успях да копирам — маркирай кода и го копирай ръчно.',
  'chat.download': 'Изтегли',
  'chat.downloadZip': 'Изтегли .zip',
  'chat.filesTitle': 'Твоят ресурс',
  'verify.title': 'Автоматични проверки',
  'verify.clean': 'Няма открити проблеми',
  'verify.details': 'Подробности',
  'verify.hide': 'Скрий',
  'verify.chip': '{sev}: {n}',
  'verify.sev.critical': 'критични',
  'verify.sev.high': 'високи',
  'verify.sev.medium': 'средни',
  'verify.sev.low': 'ниски',
  'verify.status.passed': 'успешно',
  'verify.status.failed': 'проблеми',
  'verify.status.warn': 'предупреждения',
  'verify.status.skipped': 'пропусната',
  'verify.stage.validation': 'Статична валидация',
  'verify.stage.lint': 'Линтер',
  'verify.stage.security': 'Правила за сигурност',
  'verify.stage.nui': 'NUI връзки',
  'verify.stage.manifest': 'Манифест и фреймуърк',
  'verify.stage.boot': 'Стартиране на FXServer',
  'verify.fix': 'Поправка:',
  'verify.source': 'Източник',
  'verify.more': 'Още {n} находки (предимно линтер с ниска важност) — виж README.',
  'verify.retried': 'Първата версия беше върната веднъж за автоматична корекция.',
  'verify.disclaimer': 'Автоматичните статични проверки откриват известни грешки във FiveM; те не доказват, че скриптът е сигурен. Прегледай находките преди пускане.',
  'chat.noCodeFiles': 'В този zip няма поддържани файлове с код.',
  'chat.sameFramework': 'Избери различен целеви framework от този, на който е написан кодът.',
  'chat.tooLarge': 'Кодът е твърде голям за едно конвертиране (макс. 250 000 знака).',
  'chat.stillRunning': 'Все още се създава — започна по-рано и ще се появи тук, когато приключи.',
  'chat.buildFresh': 'Създай наново от плана',
  'chat.planFramework': 'Този план е написан за {fw}. Смени framework-а на {fw}, за да го създадеш, или поискай промяната, за да се обнови планът — плановете са безплатни.',
  'chat.useFramework': 'Използвай {fw}',
  'chat.useTier': 'Смени на {tier}',
  'chat.fromPick': 'Избери…',
  'chat.pickFrom': 'Избери framework-а, на който е написан кодът.',
  'chat.needsCredits': 'Това струва {required} кредита — имаш {balance}.',
  'upgrade.title': 'Нямаш кредити',
  'upgrade.titleShort': 'Недостатъчно кредити',
  'upgrade.needs': 'Това струва {required} — остават ти {balance}.',
  'upgrade.needsTrial': 'Това струва {required} — имаш {balance} и {trial}.',
  'upgrade.trialOne': '1 пробен кредит',
  'upgrade.trialMany': '{n} пробни кредита',
  'upgrade.oneBucket': 'Едно плащане идва изцяло от платените или от пробните кредити, никога от двете заедно.',
  'upgrade.noExpiry': 'Кредитите от пакети не изтичат. Вземи пакет и продължавай.',
  'upgrade.later': 'По-късно',

  'dash.title': 'Табло',
  'dash.stat.credits': 'Кредити',
  'dash.stat.generated': 'Генерирани',
  'dash.stat.account': 'Този профил',
  'dash.stat.cost': 'Цена',
  'dash.stat.costValue': '1–8 кредита / ген.',
  'dash.balance.title': 'Баланс кредити',
  'dash.balance.note':
    'Standard: 1 кредит · Advanced: 4 кредита · RPForge 2.0: 8 кредита · кредитите от пакети не изтичат · провалените генерации са безплатни',
  'dash.recent': 'Последни генерации',
  'dash.loadFailed': 'Не успях да заредя още — опитай пак.',
  'dash.empty': 'Още няма генерации.',
  'dash.empty.cta': 'Започни да генерираш →',
  'dash.loading': 'Зарежда историята…',
  'dash.newGeneration': 'Нова генерация →',
  'dash.export.txt': 'Изтегли всичко TXT',
  'dash.export.json': 'Изтегли всичко JSON',

  'feedback.prompt': 'Проработи ли този скрипт при теб?',
  'feedback.up': 'Да, работи',
  'feedback.down': 'Не, нещо не е наред',
  'feedback.ranQuestion': 'Стартира ли на сървъра ти?',
  'feedback.ran.yes': 'Да',
  'feedback.ran.no': 'Не',
  'feedback.ran.not_tried': 'Още не е пробван',
  'feedback.commentUp': 'Има ли какво да подобрим? (по желание)',
  'feedback.commentDown': 'Какво се обърка? Грешки, липсващи функции… (по желание)',
  'feedback.send': 'Изпрати отзив',
  'feedback.thanks': 'Благодарим за отзива!',
  'feedback.edit': 'Промени',
  'feedback.saveFailed': 'Не успях да запазя отзива ти. Опитай пак.',

  'survey.title': 'Как ти се струва RP Forge?',
  'survey.intro':
    'Два бързи въпроса и още един-два по желание. Отнема около минута и ни помага да решим какво да оправим първо.',
  'survey.usefulness': 'Доколко ти беше полезен RP Forge?',
  'survey.usefulness.low': 'Не е полезен',
  'survey.usefulness.high': 'Много полезен',
  'survey.purchase': 'Купи ли кредити?',
  'survey.purchase.bought': 'Да, купих пакет',
  'survey.purchase.plan_to': 'Още не, но смятам да купя',
  'survey.purchase.no': 'Не, и засега не смятам да купувам',
  'survey.blocker': 'Какво те спира най-много?',
  'survey.blocker.price': 'Цената',
  'survey.blocker.script_quality': 'Скриптовете не работят достатъчно добре',
  'survey.blocker.not_needed': 'В момента не ми трябват още скриптове',
  'survey.blocker.missing_feature': 'Липсва функция, която ми трябва',
  'survey.blocker.other': 'Нещо друго',
  'survey.improve': 'Ако можехме да подобрим само едно нещо, кое да бъде? (по желание)',
  'survey.charsLeft': 'Остават {n} знака',
  'survey.submit': 'Изпрати отговорите',
  'survey.thanks.title': 'Благодарим!',
  'survey.thanks.body': 'Отговорите ти отиват директно при екипа, който прави RP Forge.',
  'survey.answered': 'Тази анкета вече е попълнена — благодарим!',
  'survey.expired': 'Този линк към анкетата е изтекъл.',
  'survey.invalid': 'Този линк към анкетата не е валиден. Провери дали целият линк от имейла е копиран.',
  'survey.error': 'Няма връзка със сървъра. Опитай пак след малко.',
  'survey.retry': 'Опитай пак',
  'survey.backHome': 'Към RP Forge',

  'auth.login': 'Вход',
  'auth.register': 'Създай профил',
  'auth.email': 'Имейл',
  'auth.password': 'Парола',
  'auth.forgot': 'Забравена парола?',
  'auth.forgotTitle': 'Възстанови паролата си',
  'auth.forgotSubtitle': 'Въведи имейла си и ще ти изпратим линк за възстановяване.',
  'auth.sendResetLink': 'Изпрати линк',
  'auth.resetSent': 'Ако имейлът е регистриран, линк за възстановяване е на път.',
  'auth.backToLogin': 'Обратно към вход',
  'auth.newPassword': 'Нова парола',
  'auth.confirmPassword': 'Потвърди паролата',
  'auth.resetTitle': 'Избери нова парола',
  'auth.passwordsMismatch': 'Паролите не съвпадат',
  'auth.resetDone': 'Паролата е обновена. Влез с новата парола.',
  'auth.resetInvalid': 'Този линк е невалиден или е изтекъл.',
  'auth.or': 'или',
  'auth.loginSubtitle': 'Добре дошъл отново в RP Forge',
  'auth.registerSubtitle': 'Създай профил, за да купиш кредити',
  'auth.welcomeBack': 'Добре дошъл отново!',
  'auth.welcomeCreated': 'Добре дошъл в RP Forge!',
  'auth.googleWelcome': 'Влезе с Google.',
  'auth.showPassword': 'Покажи паролата',
  'auth.hidePassword': 'Скрий паролата',
  'auth.wakingServer': 'Събуждам сървъра — първата заявка след пауза може да отнеме до 30 секунди.',
  'auth.pw.hint': 'Минимум 8 знака, с буква и цифра.',
  'auth.pw.tooWeak': 'Избери по-силна парола.',
  'auth.pw.weak': 'Слаба парола',
  'auth.pw.fair': 'Средна парола',
  'auth.pw.strong': 'Силна парола',
  'auth.pw.length': 'Поне 8 знака',
  'auth.pw.letter': 'Съдържа буква',
  'auth.pw.number': 'Съдържа цифра',
  'auth.err.invalidCredentials': 'Грешен имейл или парола.',
  'auth.err.emailTaken': 'Този имейл вече е регистриран. Влез в профила си.',
  'auth.err.pwTooShort': 'Паролата трябва да е поне 8 знака.',
  'auth.err.pwNeedsLetter': 'Паролата трябва да съдържа буква.',
  'auth.err.pwNeedsNumber': 'Паролата трябва да съдържа цифра.',
  'auth.err.invalidEmail': 'Въведи валиден имейл адрес.',
  'auth.err.disposableEmail': 'Временните имейл адреси не са позволени.',

  'err.generic': 'Нещо се обърка. Опитай пак.',
};

const DICTS: Record<Lang, Dict> = { en: EN, bg: BG };

export function readStoredLang(): Lang {
  try {
    const v = localStorage.getItem(STORAGE_KEY);
    if (v === 'bg' || v === 'en') return v;
  } catch {
    /* private mode / blocked storage — English default */
  }
  return 'en';
}

interface I18nValue {
  lang: Lang;
  setLang: (l: Lang) => void;
  t: (key: string, fallback?: string) => string;
}

const I18nContext = createContext<I18nValue>({
  lang: 'en',
  setLang: () => {},
  t: (k, fallback) => EN[k] ?? fallback ?? k,
});

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>('en');

  const setLang = useCallback((l: Lang) => {
    setLangState(l);
    try {
      localStorage.setItem(STORAGE_KEY, l);
    } catch {
      /* not persisting is survivable — the toggle still works this session */
    }
  }, []);

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const t = useCallback(
    (key: string, fallback?: string) => DICTS[lang][key] ?? EN[key] ?? fallback ?? key,
    [lang],
  );

  const value = useMemo(() => ({ lang, setLang, t }), [lang, setLang, t]);
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18nValue {
  return useContext(I18nContext);
}

/** Shorthand for components that only need the lookup. */
export function useT(): (key: string, fallback?: string) => string {
  return useI18n().t;
}
