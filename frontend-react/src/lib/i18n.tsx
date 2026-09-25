import {
  createContext, useCallback, useContext, useEffect, useMemo, useState, ReactNode,
} from 'react';

/**
 * UI language. English is the default and always the fallback.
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
  'nav.promptBuilder': 'Prompt Builder',
  'nav.scriptforge': 'ScriptForge',
  'nav.dashboard': 'Dashboard',
  'nav.admin': 'Admin',
  'nav.login': 'Log In',
  'nav.logout': 'Log Out',
  'nav.signup': 'Sign Up',
  'nav.generating': 'Generating…',
  'nav.openMenu': 'Open menu',
  'nav.closeMenu': 'Close menu',
  'nav.language': 'Language',

  // ── common
  'common.credits': 'credits',
  'common.credit': 'credit',
  'common.topUp': 'Top up →',
  'common.loading': 'Loading…',
  'common.copy': 'Copy',
  'common.copied': 'Copied!',
  'common.download': 'Download',
  'common.close': 'Close',
  'common.cancel': 'Cancel',
  'common.retry': 'Try again',
  'common.optional': '(optional)',
  'common.buyCredits': 'Buy Credits →',

  // ── ScriptForge
  'sf.title': 'ScriptForge',
  'sf.subtitle':
    'Generate complete FiveM resources or convert between QBCore, ESX, Qbox & Standalone.',
  'sf.tab.generator': 'Script Generator',
  'sf.tab.converter': 'Framework Converter',
  'sf.tab.history': 'History',
  'sf.generator.heading': 'Script Generator',
  'sf.generator.sub': 'Describe your script — get a full resource',
  'sf.field.framework': 'Framework',
  'sf.field.model': 'Model',
  'sf.model.new': 'New',
  'sf.model.issue': 'Issues',
  'sf.model.standard.issue': 'The Standard model has some issues right now and isn\u2019t working. We\u2019re fixing it as soon as possible \u2014 please use Advanced in the meantime.',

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
  'chat.stayOnPage': 'Keep this page open until it finishes — leaving cancels it and nothing is charged.',
  'chat.planFree': 'Plans are free. You only pay when you build or convert.',
  'chat.connectionLost': 'Connection lost — no credits were charged.',
  'chat.signIn.title': 'Sign in to start building',
  'chat.signIn.body': 'ScriptForge chats are saved to your account.',
  'chat.signIn.cta': 'Sign in',
  'chat.copy': 'Copy',
  'chat.copied': 'Copied!',
  'chat.download': 'Download',
  'chat.downloadZip': 'Download .zip',
  'chat.filesTitle': 'Your resource',
  'chat.noCodeFiles': 'No supported code files found in that zip.',
  'sf.model.standard.description': 'RPForge 1.1 — fast, high-quality default for most scripts.',
  'sf.model.advanced.description': 'RPForge 1.2 — for complex multi-file resources and NUI-heavy scripts.',
  'sf.model.pro.description': 'RPForge 2.0 — deeper reasoning for demanding scripts and complex logic. Allow extra time before code appears.',
  'sf.model.unknown.description': 'The selected model and its credit cost apply to this generation.',
  'sf.model.standard.estimate': 'Standard tier — usually 10–40 seconds.',
  'sf.model.advanced.estimate': 'Advanced tier — complex or multi-file resources can take 2–5 minutes.',
  'sf.model.pro.estimate': 'RPForge 2.0 — deeper reasoning can take several minutes before code appears. You can navigate away while it runs.',
  'sf.model.unknown.estimate': 'Generation time depends on the model and script complexity.',
  'sf.model.pro.starting': 'RPForge 2.0 is preparing your script…',
  'sf.model.pro.waiting': 'Waiting for the first code from RPForge 2.0. Extra reasoning happens before the code starts streaming.',
  'sf.stream.starting': 'Starting…',
  'sf.field.features': 'Features',
  'sf.field.description': 'Script Description',
  'sf.hint.moreDetail': 'More detail = better output',
  'sf.btn.generate': 'Generate Script',
  'sf.btn.generating': 'Generating…',
  'sf.btn.insufficient': 'Insufficient credits',
  'sf.empty.title': 'Nothing generated yet',
  'sf.empty.body':
    'Describe the script you want and click Generate — the files appear here.',
  'sf.error.title': 'Generation failed',
  'sf.converter.heading': 'Framework Converter',
  'sf.converter.sub': 'QBCore ↔ ESX ↔ Qbox ↔ Standalone — single file or a whole resource',
  'sf.converter.from': 'From',
  'sf.converter.to': 'To',
  'sf.converter.input': 'Input',
  'sf.converter.paste': 'Paste Code',
  'sf.converter.upload': 'Upload Resource .zip',
  'sf.converter.sameFramework': 'Source and target must be different.',
  'sf.btn.convert': 'Convert',
  'sf.btn.converting': 'Converting…',
  'sf.history.empty': 'No ScriptForge generations yet.',
  'sf.history.locked': 'Log in to see your generation history.',
  'sf.bg.notice': 'Bulgarian detected — your request is translated to English before generating.',

  'sf.feature.progressBar': 'Progress Bar',
  'sf.feature.policeAlert': 'Police Alert',
  'sf.feature.nuiMenu': 'NUI Menu',
  'sf.feature.database': 'MySQL / DB',
  'sf.feature.jobCheck': 'Job Check',
  'sf.feature.itemSystem': 'Item System',
  'sf.feature.antiTamper': 'Anti-Tamper Events',
  'sf.placeholder.description':
    "Describe what your script should do. Be specific — include job requirements, trigger key, items used, reward amounts, etc.\n\ne.g. A QBCore drug lab where players with the chemist job craft cocaine. 30 second progress bar. Sends police alert when crafting starts.",
  'sf.cost.willUse': 'This generation will use {n} {credits}.',
  'sf.cost.short': 'This tier needs {n} {credits}; you have {have} —',
  'sf.cost.buyPack': 'buy a pack',
  'sf.cost.orStandard': 'or pick Standard.',
  'sf.banner.filesHere': 'Your resource files will appear here.',
  'sf.banner.filesHereBody':
    "Describe your script, pick a framework, and click Generate — you'll get a complete, ready-to-install FiveM resource.",
  'pb.cost.willUse': 'This will use 1 credit.',

  // ── Prompt Builder
  'pb.title': 'Prompt Builder',
  'pb.sub': 'Vague is fine — the AI fills in the specifics',
  'pb.field.idea': 'Rough Idea',
  'pb.btn.expand': 'Expand Into Prompt',
  'pb.btn.expanding': 'Expanding…',
  'pb.empty.title': 'Your detailed prompt appears here',
  'pb.empty.body': 'Type a rough idea — the AI writes the full ScriptForge prompt.',
  'pb.btn.sendToForge': 'Send to ScriptForge →',
  'pb.bg.notice': 'Written in Bulgarian — the prompt below is the English version you can edit.',

  // ── Dashboard
  'dash.title': 'Dashboard',
  'dash.stat.credits': 'Credits',
  'dash.stat.generated': 'Generated',
  'dash.stat.account': 'This Account',
  'dash.stat.cost': 'Cost',
  'dash.stat.costValue': '1–8 credits / gen',
  'dash.balance.title': 'Credit Balance',
  'dash.balance.note':
    'Standard: 1 credit · Advanced: 4 credits · RPForge 2.0: 8 credits · credits never expire · failed generations are free',
  'dash.recent': 'Recent Generations',
  'dash.recent.last10': 'Last 10',
  'dash.empty': 'No generations yet.',
  'dash.empty.cta': 'Start Generating →',
  'dash.loading': 'Loading history…',
  'dash.newGeneration': 'New Generation →',
  'dash.export.txt': 'Export All TXT',
  'dash.export.json': 'Export All JSON',

  // ── auth
  'auth.login': 'Log In',
  'auth.register': 'Create Account',
  'auth.email': 'Email',
  'auth.password': 'Password',
  'auth.noAccount': "Don't have an account?",
  'auth.haveAccount': 'Already have an account?',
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
  'auth.google': 'Continue with Google',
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
  'err.network': 'Could not reach the server. Check your connection.',
  'err.credits': 'Not enough credits for this generation.',
  'err.emptyIdea': 'Describe your idea in a few words first.',
};

const BG: Dict = {
  'nav.home': 'Начало',
  'nav.pricing': 'Цени',
  'nav.promptBuilder': 'Промпт билдър',
  'nav.scriptforge': 'ScriptForge',
  'nav.dashboard': 'Табло',
  'nav.admin': 'Админ',
  'nav.login': 'Вход',
  'nav.logout': 'Изход',
  'nav.signup': 'Регистрация',
  'nav.generating': 'Генерира се…',
  'nav.openMenu': 'Отвори менюто',
  'nav.closeMenu': 'Затвори менюто',
  'nav.language': 'Език',

  'common.credits': 'кредита',
  'common.credit': 'кредит',
  'common.topUp': 'Зареди →',
  'common.loading': 'Зарежда…',
  'common.copy': 'Копирай',
  'common.copied': 'Копирано!',
  'common.download': 'Изтегли',
  'common.close': 'Затвори',
  'common.cancel': 'Отказ',
  'common.retry': 'Опитай пак',
  'common.optional': '(по избор)',
  'common.buyCredits': 'Купи кредити →',

  'sf.title': 'ScriptForge',
  'sf.subtitle':
    'Генерирай цели FiveM ресурси или конвертирай между QBCore, ESX, Qbox и Standalone.',
  'sf.tab.generator': 'Генератор на скриптове',
  'sf.tab.converter': 'Конвертор на фреймуърк',
  'sf.tab.history': 'История',
  'sf.generator.heading': 'Генератор на скриптове',
  'sf.generator.sub': 'Опиши скрипта си — получаваш цял ресурс',
  'sf.field.framework': 'Фреймуърк',
  'sf.field.model': 'Модел',
  'sf.model.new': 'Нов',
  'sf.model.issue': 'Проблем',
  'sf.model.standard.issue': 'Моделът Standard има проблеми в момента и не работи. Оправяме го възможно най-скоро — дотогава използвай Advanced.',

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
  'chat.stayOnPage': 'Остави страницата отворена до края — ако излезеш, се отказва и нищо не се таксува.',
  'chat.planFree': 'Плановете са безплатни. Плащаш само когато създаваш или конвертираш.',
  'chat.connectionLost': 'Връзката прекъсна — не са таксувани кредити.',
  'chat.signIn.title': 'Влез, за да започнеш',
  'chat.signIn.body': 'Чатовете в ScriptForge се пазят в профила ти.',
  'chat.signIn.cta': 'Вход',
  'chat.copy': 'Копирай',
  'chat.copied': 'Копирано!',
  'chat.download': 'Изтегли',
  'chat.downloadZip': 'Изтегли .zip',
  'chat.filesTitle': 'Твоят ресурс',
  'chat.noCodeFiles': 'В този zip няма поддържани файлове с код.',
  'sf.model.standard.description': 'RPForge 1.1 — бърз и качествен избор за повечето скриптове.',
  'sf.model.advanced.description': 'RPForge 1.2 — за сложни ресурси с много файлове и скриптове с NUI интерфейс.',
  'sf.model.pro.description': 'RPForge 2.0 — по-задълбочено обмисляне за взискателни скриптове и сложна логика. Нужно е повече време, преди да се появи кодът.',
  'sf.model.unknown.description': 'Избраният модел и цената му в кредити важат за тази генерация.',
  'sf.model.standard.estimate': 'Standard — обикновено 10–40 секунди.',
  'sf.model.advanced.estimate': 'Advanced — сложните ресурси или тези с много файлове могат да отнемат 2–5 минути.',
  'sf.model.pro.estimate': 'RPForge 2.0 — обмислянето може да отнеме няколко минути, преди да се появи кодът. Можеш да отвориш друга страница, докато работи.',
  'sf.model.unknown.estimate': 'Времето за генериране зависи от модела и сложността на скрипта.',
  'sf.model.pro.starting': 'RPForge 2.0 подготвя скрипта ти…',
  'sf.model.pro.waiting': 'Изчаква се първият код от RPForge 2.0. Допълнителното обмисляне се извършва, преди кодът да започне да се появява.',
  'sf.stream.starting': 'Стартира се…',
  'sf.field.features': 'Функции',
  'sf.field.description': 'Описание на скрипта',
  'sf.hint.moreDetail': 'Повече детайли = по-добър резултат',
  'sf.btn.generate': 'Генерирай скрипт',
  'sf.btn.generating': 'Генерира се…',
  'sf.btn.insufficient': 'Недостатъчно кредити',
  'sf.empty.title': 'Още нищо не е генерирано',
  'sf.empty.body': 'Опиши какъв скрипт искаш и натисни Генерирай — файловете се появяват тук.',
  'sf.error.title': 'Генерирането се провали',
  'sf.converter.heading': 'Конвертор на фреймуърк',
  'sf.converter.sub': 'QBCore ↔ ESX ↔ Qbox ↔ Standalone — един файл или цял ресурс',
  'sf.converter.from': 'От',
  'sf.converter.to': 'Към',
  'sf.converter.input': 'Вход',
  'sf.converter.paste': 'Постави код',
  'sf.converter.upload': 'Качи ресурс .zip',
  'sf.converter.sameFramework': 'Източникът и целта трябва да са различни.',
  'sf.btn.convert': 'Конвертирай',
  'sf.btn.converting': 'Конвертира се…',
  'sf.history.empty': 'Още няма генерации в ScriptForge.',
  'sf.history.locked': 'Влез в профила си, за да видиш историята.',
  'sf.bg.notice': 'Разпознат български — заявката се превежда на английски преди генериране.',

  'sf.feature.progressBar': 'Прогрес бар',
  'sf.feature.policeAlert': 'Сигнал до полицията',
  'sf.feature.nuiMenu': 'NUI меню',
  'sf.feature.database': 'MySQL / БД',
  'sf.feature.jobCheck': 'Проверка на работа',
  'sf.feature.itemSystem': 'Система с предмети',
  'sf.feature.antiTamper': 'Защита от подправяне',
  'sf.placeholder.description':
    'Опиши какво трябва да прави скриптът. Бъди конкретен — работа, клавиш, предмети, суми за награда и т.н.\n\nнапр. QBCore лаборатория за дрога, където играчи с работа chemist правят кокаин. 30 секунди прогрес бар. Праща сигнал до полицията при започване.',
  'sf.cost.willUse': 'Тази генерация ще използва {n} {credits}.',
  'sf.cost.short': 'Този модел иска {n} {credits}; имаш {have} —',
  'sf.cost.buyPack': 'купи пакет',
  'sf.cost.orStandard': 'или избери Standard.',
  'sf.banner.filesHere': 'Файловете на ресурса ти ще се появят тук.',
  'sf.banner.filesHereBody':
    'Опиши скрипта, избери фреймуърк и натисни Генерирай — получаваш цял, готов за инсталиране FiveM ресурс.',
  'pb.cost.willUse': 'Това ще използва 1 кредит.',

  'pb.title': 'Промпт билдър',
  'pb.sub': 'Може и общо — AI-ът допълва детайлите',
  'pb.field.idea': 'Обща идея',
  'pb.btn.expand': 'Разгърни в промпт',
  'pb.btn.expanding': 'Разгръща се…',
  'pb.empty.title': 'Подробният ти промпт се появява тук',
  'pb.empty.body': 'Напиши обща идея — AI-ът написва пълния ScriptForge промпт.',
  'pb.btn.sendToForge': 'Изпрати към ScriptForge →',
  'pb.bg.notice': 'Написано на български — промптът по-долу е английската версия, която можеш да редактираш.',

  'dash.title': 'Табло',
  'dash.stat.credits': 'Кредити',
  'dash.stat.generated': 'Генерирани',
  'dash.stat.account': 'Този профил',
  'dash.stat.cost': 'Цена',
  'dash.stat.costValue': '1–8 кредита / ген.',
  'dash.balance.title': 'Баланс кредити',
  'dash.balance.note':
    'Standard: 1 кредит · Advanced: 4 кредита · RPForge 2.0: 8 кредита · кредитите не изтичат · провалените генерации са безплатни',
  'dash.recent': 'Последни генерации',
  'dash.recent.last10': 'Последни 10',
  'dash.empty': 'Още няма генерации.',
  'dash.empty.cta': 'Започни да генерираш →',
  'dash.loading': 'Зарежда историята…',
  'dash.newGeneration': 'Нова генерация →',
  'dash.export.txt': 'Изтегли всичко TXT',
  'dash.export.json': 'Изтегли всичко JSON',

  'auth.login': 'Вход',
  'auth.register': 'Създай профил',
  'auth.email': 'Имейл',
  'auth.password': 'Парола',
  'auth.noAccount': 'Нямаш профил?',
  'auth.haveAccount': 'Вече имаш профил?',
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
  'auth.google': 'Продължи с Google',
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
  'err.network': 'Сървърът е недостъпен. Провери връзката си.',
  'err.credits': 'Нямаш достатъчно кредити за тази генерация.',
  'err.emptyIdea': 'Опиши идеята си с няколко думи първо.',
};

const DICTS: Record<Lang, Dict> = { en: EN, bg: BG };

/** Cyrillic anywhere in the text — the UI hint that the request will be
 *  translated to English before it reaches a model. */
export function hasCyrillic(text: string): boolean {
  return /[\u0400-\u04FF]/.test(text || '');
}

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
  const [lang, setLangState] = useState<Lang>(readStoredLang);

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
