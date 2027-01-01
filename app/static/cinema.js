(() => {
'use strict';
const META = document.querySelector('meta[name=ct]');
const SECRET = META.content;
const $ = (q, root = document) => root.querySelector(q);
const $$ = (q, root = document) => [...root.querySelectorAll(q)];
let lang = 'en', data = null, known = null, view = 'home', answering = false;
const T = (en, ar) => lang === 'ar' ? ar : en;
const pair = text => { const [en, ar] = text.split('|'); return T(en, ar ?? en); };
const el = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
};
const num = (value, digits = 0) => new Intl.NumberFormat('en-US', {maximumFractionDigits: digits, minimumFractionDigits: digits}).format(Number(value || 0));
const comma = () => T(', ', '، ');

// ------------------------------------------------------------------------------------------------------------- words
const GENRES = {Action: 'أكشن', Adventure: 'مغامرة', Animation: 'رسوم متحركة', Biography: 'سيرة', Comedy: 'كوميديا', Crime: 'جريمة', Documentary: 'وثائقي',
    Drama: 'دراما', Family: 'عائلي', Fantasy: 'فانتازيا', History: 'تاريخ', Horror: 'رعب', Music: 'موسيقى', Musical: 'موسيقي', Mystery: 'غموض', Romance: 'رومانسية',
    'Sci-Fi': 'خيال علمي', 'Science Fiction': 'خيال علمي', 'Sci-Fi & Fantasy': 'خيال علمي وفانتازيا', 'Action & Adventure': 'أكشن ومغامرة', 'War & Politics': 'حرب وسياسة',
    Sport: 'رياضة', Thriller: 'إثارة', War: 'حرب', Western: 'غرب أمريكي', 'TV Movie': 'فيلم تلفزيوني', Short: 'قصير', 'Reality-TV': 'واقعي', News: 'أخبار', 'Film-Noir': 'نوار', Kids: 'أطفال'};
const genre = name => T(name, GENRES[name] || name);
const SHELF = {loved: ['Liked', 'أعجبني'], okay: ['Okay', 'مقبول'], below: ['Below par', 'دون المستوى'], disliked: ['Disliked', 'لم يعجبني'], ignored: ['Not for me', 'لا يهمني'],
    watch: ['To Watch', 'قائمة المشاهدة'], archive: ['Archive', 'الأرشيف'], unseen: ['Not watched', 'لم أشاهده'], skip: ['Skipped', 'متروك'], new: ['New', 'الأعمال الجديدة'], library: ['My Library', 'مكتبتي']};
const shelf = name => T(...(SHELF[name] || [name, name]));
const LOOK = {loved: 'liked', okay: 'watched', below: 'watched', disliked: 'disliked', ignored: 'watched'};
const HINT = {loved: ['I liked it', 'أعجبني العمل'], okay: ['Near my taste, but weakly made', 'قريب من ذائقتي، لكن تنفيذه ضعيف'],
    below: ['Watched it and it did not reach me. Not bad', 'شاهدته ولم أتفاعل معه، وليس سيئًا'], disliked: ['I did not like it', 'لم يعجبني العمل'],
    unseen: ['You have not watched it: it gets a fit, and takes its place by it', 'لم تشاهده: تظهر له درجة، ويأخذ مكانه بها'],
    ignored: ['Not watched and never will be: its story is not for you. Teaches the anticipation', 'لم تشاهده ولن تشاهده لأن قصته لا تروق لك. يعلّم عدسة الترقّب']};
const NAMES = {omdb: 'OMDb', tmdb: 'TMDb'};
const ERRORS = {
    no_key: e => T(`Link ${NAMES[e.provider]} first, from Settings.`, `اربط ${NAMES[e.provider]} أولًا من الإعدادات.`),
    bad_key: e => T(`${NAMES[e.provider]} did not accept this key. Copy it again; a new OMDb key works only after you press the link in their e-mail.`, `لم يقبل ${NAMES[e.provider]} هذا المفتاح. انسخه من جديد، ومفتاح OMDb الجديد لا يعمل إلا بعد ضغط رابط التفعيل في بريدك.`),
    limit: e => T(`${NAMES[e.provider]}'s free limit for today is used up. It opens again within a day.`, `انتهى حد ${NAMES[e.provider]} المجاني لليوم، ويعود خلال يوم.`),
    offline: e => T(`${NAMES[e.provider]} could not be reached. Check the internet and try again.`, `تعذر الوصول إلى ${NAMES[e.provider]}. تحقق من الإنترنت وأعد المحاولة.`),
    service: e => T(`${NAMES[e.provider]} is not answering now. Try again later.`, `خدمة ${NAMES[e.provider]} لا تستجيب الآن. حاول لاحقًا.`),
    not_found: () => T('No such title was found.', 'لم يُعثر على هذا العمل.'),
    short: () => T('Type at least two letters.', 'اكتب حرفين على الأقل.'),
    rating: () => T('Choose a rating from 1 to 10.', 'اختر تقييمًا من 1 إلى 10.'),
    same: e => T(`It is already in «${shelf(e.at)}».`, `العمل موجود في «${shelf(e.at)}».`),
    bad_file: () => T('This file is not a copy saved by this app.', 'هذا الملف ليس نسخة محفوظة من هذا التطبيق.'),
    bad_list: () => T('No titles were found in this file. Choose the CSV file exported from IMDb.', 'لا أعمال في هذا الملف. اختر ملف CSV المصدّر من IMDb.'),
    disk: () => T('The library could not be saved on this computer. Check the free space.', 'تعذر حفظ المكتبة على الجهاز. تحقق من المساحة الفارغة.'),
};
const says = error => (ERRORS[error.code] || (() => T('Something went wrong. Try again.', 'حدث خطأ غير متوقع. أعد المحاولة.')))(error);

// ------------------------------------------------------------------------------------------------------------ server
async function api(command, body = {}) {
    let reply, told = {};
    try {
        reply = await fetch(`/api/${command}`, {method: 'POST', headers: {'Content-Type': 'application/json', 'x-ct': SECRET}, body: JSON.stringify(body)});
        told = await reply.json();
    } catch (_) { throw Object.assign(new Error('closed'), {code: 'unexpected'}); }
    if (!reply.ok) throw Object.assign(new Error(told.error), {...told, code: told.error});
    return told;
}
let toastTimer;
function toast(message, type = '') {
    const node = $('#toast');
    node.textContent = message;
    node.className = `toast show ${type}`.trim();
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { node.className = 'toast'; }, 4200);
}
/** Runs a command from a button: busy meanwhile, and a failure is said in plain words. */
async function press(button, work, busy = '…') {
    const was = button ? [...button.childNodes] : null;
    if (button) { button.disabled = true; button.replaceChildren(busy); }
    try { return await work(); } catch (error) { toast(says(error), 'error'); return null; } finally {
        if (button) { button.disabled = false; button.replaceChildren(...was); }
    }
}
async function act(button, command, body, done) {
    const told = await press(button, () => api(command, body));
    if (!told) return false;
    take(told);
    if (done) toast(done, 'success');
    return true;
}

// ------------------------------------------------------------------------------------------------------------- cards
/** Draws a list again without touching the cards that did not change, so nothing blinks and the place in the page stays. */
function fill(root, items, make, empty) {
    const old = new Map($$(':scope > [data-key]', root).map(node => [node.dataset.key, node]));
    const nodes = items.map(item => {
        const key = item.const, sign = lang + JSON.stringify(item);
        const have = old.get(key);
        if (have && have.sign === sign) return have;
        const node = make(item);
        node.dataset.key = key;
        node.sign = sign;
        return node;
    });
    if (!nodes.length && empty) nodes.push(typeof empty === 'string' ? el('div', 'empty-row', empty) : empty);
    const at = root.scrollTop;
    if (nodes.length !== root.childNodes.length || nodes.some((node, n) => node !== root.childNodes[n])) root.replaceChildren(...nodes);
    root.scrollTop = at;
}
function cover(item) {
    const node = el('div', 'poster-ph drawn');
    const hue = [...item.const].reduce((sum, c) => (sum * 31 + c.charCodeAt(0)) % 360, 7);
    node.style.setProperty('--hue', hue);
    node.append(el('b', '', item.title), el('small', '', item.year));
    node.dir = 'auto';
    return node;
}
function poster(item) {
    if (!item.poster) return cover(item);
    const img = el('img');
    img.src = item.poster;
    img.alt = '';
    img.loading = 'lazy';
    img.addEventListener('error', () => img.replaceWith(cover(item)));
    return img;
}
const isSeries = item => item.type === 'series';
const kind = item => isSeries(item) ? T('Series', 'مسلسل') : T('Film', 'فيلم');
const scoreLook = score => score >= 80 ? 'hi' : score >= 50 ? 'mid' : '';
function compact(n) {
    n = Number(n) || 0;
    const short = (v, unit) => `${v >= 10 ? Math.round(v) : v.toFixed(1).replace(/\.0$/, '')}${unit}`;
    return n >= 1e9 ? short(n / 1e9, 'B') : n >= 1e6 ? short(n / 1e6, 'M') : n >= 1e3 ? short(n / 1e3, 'K') : n ? String(n) : '—';
}
function seasonsText(n) {
    if (lang === 'en') return n === 1 ? '1 full season' : `${n} full seasons`;
    return n === 1 ? 'موسم مكتمل' : n === 2 ? 'موسمان مكتملان' : n <= 10 ? `${n} مواسم مكتملة` : `${n} موسمًا مكتملًا`;
}
function metrics(item) {
    const row = el('div', 'metric-row'), seg = el('span', 'metric-seg');
    const link = el('a', 'imdb-badge');
    link.href = `https://www.imdb.com/title/${item.const}/`;
    link.target = '_blank';
    link.rel = 'noopener';
    link.title = T('Its page on IMDb', 'صفحة العمل في IMDb');
    if (item.imdb) link.append(el('b', '', item.imdb.toFixed(1)), el('i', '', '/'), el('span', '', compact(item.votes)));
    else link.append(el('b', '', '↗'));
    seg.append(link);
    if (!isSeries(item) && (item.budget || item.revenue)) {
        const money = el('span', 'money-badge');
        money.append(el('b', '', compact(item.budget)), el('i', '', ' → '), el('span', '', compact(item.revenue)));
        money.title = T(`Cost ${item.budget ? '$' + num(item.budget) : 'unknown'} · income ${item.revenue ? '$' + num(item.revenue) : 'unknown'}`,
            `التكلفة ${item.budget ? '$' + num(item.budget) : 'غير معروفة'} · الإيرادات ${item.revenue ? '$' + num(item.revenue) : 'غير معروفة'}`);
        seg.append(money);
    }
    row.append(seg);
    return row;
}
function reasons(why) {
    if (!why) return '';
    const say = one => one.kind === 'near' ? T(`close to ${one.name}`, `قريب من ${one.name}`)
        : one.kind === 'genre' ? T(`${genre(one.name)} (liked ${one.loved} of ${one.of})`, `${genre(one.name)} (أعجبك ${one.loved} من ${one.of})`)
        : T(`${one.name} (liked ${one.loved} of ${one.of})`, `${one.name} (أعجبك ${one.loved} من ${one.of})`);
    const parts = [];
    if (why.for.length) parts.push(T('For: ', 'يوافقك: ') + why.for.slice(0, 3).map(say).join(comma()));
    if (why.against.length) parts.push(T('Against: ', 'يعارضك: ') + why.against.slice(0, 2).map(say).join(comma()));
    return parts.join(' · ');
}
function flag(text, look = '') { return el('span', `new-flag ${look}`.trim(), text); }
function button(text, look, work, title) {
    const node = el('button', look, text);
    node.type = 'button';
    if (title) node.title = title;
    node.addEventListener('click', () => work(node));
    return node;
}
/** The one shape of every card: the poster, then the name with its number, the facts, the story, the marks and the buttons. */
function card(item, {badge, flags = [], actions = [], note = '', look = ''} = {}) {
    const node = el('article', `new-card ${look}`.trim()), body = el('div', 'new-card-body'), top = el('div', 'new-card-top');
    const title = el('h3', '', item.title);
    title.dir = 'auto';
    title.append(el('small', '', `${item.year || '—'} · ${kind(item)}`));
    top.append(title);
    if (badge !== null) top.append(badge || scoreBadge(item));
    const meta = el('div', 'new-meta', [item.runtime ? T(`${item.runtime} min`, `${item.runtime} دقيقة`) : '', item.genres.slice(0, 3).map(genre).join(comma()),
        isSeries(item) && item.whole ? seasonsText(item.whole) : '', item.network || ''].filter(Boolean).join(' · '));
    body.append(top, meta);
    if (item.directors.length) body.append(el('div', 'new-meta', T('By ', 'إخراج ') + item.directors.slice(0, 2).join(comma())));
    body.append(metrics(item));
    if (item.plot) { const p = el('p', 'new-summary', item.plot); p.dir = 'auto'; p.title = item.plot; body.append(p); }
    if (note) { const p = el('p', 'new-reason', note); p.title = note; body.append(p); }
    if (flags.length) { const row = el('div', 'new-flags'); row.append(...flags); body.append(row); }
    if (actions.length) { const row = el('div', 'new-actions'); row.append(...actions); body.append(row); }
    node.append(poster(item), body);
    return node;
}
function scoreBadge(item) {
    const node = el('div', `new-score ${item.score == null ? '' : scoreLook(item.score)}`.trim(), item.score == null ? '—' : `${item.score}`);
    node.append(el('small', '', item.score == null ? T('not yet', 'لم يُحسب') : T('Fit', 'مدى القابلية')));
    return node;
}
const aheadFlag = item => item.ahead == null ? [] : [flag(T(`🔭 Anticipation ${item.ahead}`, `🔭 الترقّب ${item.ahead}`), item.ahead >= 60 ? 'proof' : '')];
function wantButton(item) {
    return button(item.want ? T('★ In Watchlist', '★ أرغب بمشاهدته') : T('☆ I want to watch it', '☆ أرغب بمشاهدته'), item.want ? 'want on' : 'want',
        b => act(b, 'want', {id: item.const, on: !item.want}), T('Shows it in Watchlist, and it stays in the list whatever its fit', 'يظهر في «أرغب بمشاهدته»، ويبقى في القائمة مهما كانت درجته'));
}
function forwardButton(item, from) {
    return button(T('🔭 Looking forward', '🔭 أترقبه') + (item.forward ? ' ✓' : ''), `anticipate${item.forward ? ' on' : ''}`,
        b => act(b, 'forward', {id: item.const, on: !item.forward, from}), T('You waited for it before watching. It teaches the anticipation and moves nothing', 'كنت تترقبه قبل مشاهدته. يعلّم عدسة الترقّب ولا ينقل العمل من مكانه'));
}
function ignoreButton(item) {
    return button('⊘ ' + shelf('ignored'), 'anticipate not-interested', b => act(b, 'judge', {id: item.const, shelf: 'ignored'}, T(`«${item.title}» moved to «Not for me».`, `نُقل «${item.title}» إلى «لا يهمني».`)), T(...HINT.ignored));
}
const judgeButtons = item => ['loved', 'disliked', 'okay', 'below'].map(name => button(shelf(name), name === 'loved' ? 'add' : '', () => decide(item, name), T(...HINT[name])));

// ---------------------------------------------------------------------------------------------------------- questions
let answerAsk = null;
function ask({icon = '✓', title, text, confirm, rating = false}) {
    $('#ask-icon').textContent = icon;
    $('#ask-title').textContent = title;
    $('#ask-text').textContent = text;
    $('#ask-confirm').textContent = confirm;
    $('#ask-rating-field').hidden = !rating;
    $('#ask-rating').value = '';
    $('#ask-modal').hidden = false;
    (rating ? $('#ask-rating') : $('#ask-confirm')).focus();
    return new Promise(resolve => { answerAsk = resolve; });
}
function closeAsk(said) {
    if (said && !$('#ask-rating-field').hidden && !$('#ask-rating').value) { toast(ERRORS.rating(), 'error'); $('#ask-rating').focus(); return; }
    $('#ask-modal').hidden = true;
    const done = answerAsk;
    answerAsk = null;
    if (done) done(said ? {rating: $('#ask-rating').value} : null);
}
let recent = '';
async function decide(item, name) {
    const said = await ask({icon: {loved: '✓', okay: '✔', below: '◉', disliked: '×'}[name], title: shelf(name), rating: name === 'loved', confirm: T(`Move to ${shelf(name)}`, `نقل إلى ${shelf(name)}`),
        text: T(`«${item.title}» moves to «${shelf(name)}» in your library.`, `يُنقل «${item.title}» إلى «${shelf(name)}» في مكتبتك.`)});
    if (!said) return;
    recent = item.const;
    await act(null, 'judge', {id: item.const, shelf: name, rating: said.rating || null}, T(`«${item.title}» is in «${shelf(name)}».`, `«${item.title}» في «${shelf(name)}».`));
}

// ------------------------------------------------------------------------------------------------------------- home
const notYet = () => data.learning ? T('Learning…', 'يتعلّم…') : T('Not enough yet.', 'لا بيانات كافية بعد.');
function bars(target, rows, valueOf, labelOf) {
    const max = Math.max(...rows.map(valueOf), 1);
    $(target).replaceChildren(...(rows.length ? rows.map(item => {
        const row = el('div', 'fp-bar'), track = el('i'), part = el('em');
        part.style.width = `${Math.max(6, valueOf(item) * 100 / max)}%`;
        track.append(part);
        row.append(el('span', '', genre(item.name)), track, el('b', '', labelOf(item)));
        row.firstChild.title = genre(item.name);
        row.lastChild.dir = 'ltr';
        return row;
    }) : [el('p', 'fp-empty', notYet())]));
}
function fitChips() {
    ['#fp-directors', '#fp-best'].forEach(q => {
        const root = $(q);
        if (!root.offsetParent) return;
        const limit = root.getBoundingClientRect().bottom + .5;
        [...root.children].forEach(chip => { chip.hidden = false; });
        [...root.children].forEach(chip => { chip.hidden = chip.getBoundingClientRect().bottom > limit; });
    });
}
function tasteRows() {
    const {loved, disliked} = data.summary;
    const rows = data.taste.genres.map(g => ({...g, draw: loved ? Math.round(g.loved * 100 / loved) : 0, push: disliked ? Math.round(g.disliked * 100 / disliked) : 0}));
    return {draws: rows.filter(g => g.loved).sort((a, b) => b.draw - a.draw).slice(0, 6), off: rows.map(g => ({...g, gap: g.push - g.draw})).filter(g => g.gap > 0).sort((a, b) => b.gap - a.gap).slice(0, 6)};
}
/** Counted from the library itself: the engine's own count waits for it to finish learning. */
const judged = () => data.summary.loved + data.summary.disliked;
const trustText = () => ({rough: T('A rough guess so far', 'تقدير أولي حتى الآن'), fair: T('Fairly dependable', 'دقة متوسطة'), sure: T('Dependable', 'دقة جيدة')})[data.engine.trust];
function teachWords() {
    const {sure, rough} = data.engine, count = judged();
    if (!data.engine.ready && !(data.learning && data.summary.loved >= 5)) return [T('Start here: what did you think of these?', 'ابدأ من هنا: ما رأيك في هذه الأعمال؟'),
        T('Answer about some of 500 widely watched titles. Your fit appears from the fifth title you like. No key and no internet needed.', 'أجب عن بعضٍ من 500 عمل واسع المشاهدة، وتظهر درجاتك من خامس عمل يعجبك. بلا مفتاح ولا إنترنت.')];
    const left = Math.max(0, (count < rough ? rough : sure) - count);
    return [T(`Your fit has learned from ${num(count)} verdicts. ${data.engine.ready ? trustText() : T('Learning now', 'يتعلّم الآن')}.`, `تعلّمت درجاتك من ${num(count)} حكمًا. ${data.engine.ready ? trustText() : T('Learning now', 'يتعلّم الآن')}.`),
        count < rough ? T(`${num(left)} more «Liked» or «Disliked» answers make it clearly better. Answer whenever you like, a few at a time.`, `${num(left)} جوابًا آخر بـ«أعجبني» أو «لم يعجبني» تجعلها أدق بوضوح. أجب متى شئت، قليلًا قليلًا.`)
            : T(`${num(left)} more make it dependable. Answer whenever you like.`, `${num(left)} جوابًا آخر تجعلها أدق وأنفع. أجب متى شئت.`)];
}
function renderHome() {
    const s = data.summary, e = data.engine;
    for (const name of ['loved', 'disliked', 'watch', 'want', 'archive']) $(`#stat-${name}`).textContent = num(s[name]);
    $('#stat-average').textContent = s.average ? num(s.average, 2) : '—';
    $('#stat-featured').textContent = num(s.rated10 + s.rated9);
    $('#stat-featured-breakdown').textContent = `10/10 ${s.rated10} · 9/10 ${s.rated9}`;
    const note = $('#teach-note');
    note.hidden = judged() >= e.sure;
    [$('#teach-note-title').textContent, $('#teach-note-text').textContent] = teachWords();
    $('#teach-note-road').style.width = `${Math.min(100, judged() * 100 / e.sure)}%`;
    $('#teach-note-go').textContent = judged() ? T('Answer more', 'أجب عن المزيد') : T('Start', 'ابدأ');
    const health = $('#data-health'), stopped = Object.entries(data.refused)[0];
    health.classList.toggle('busy', data.learning || data.scanning);
    health.classList.toggle('bad', !!stopped && !data.learning);
    health.lastElementChild.textContent = data.learning ? T('Learning…', 'يتعلّم…') : data.scanning ? T('Looking for what is new…', 'يبحث عن الجديد…')
        : stopped ? ({limit: T(`${NAMES[stopped[0]]}: today's limit is used up`, `${NAMES[stopped[0]]}: انتهى حد اليوم`), bad_key: T(`${NAMES[stopped[0]]}: the key was refused`, `${NAMES[stopped[0]]}: المفتاح مرفوض`)})[stopped[1]] || T(`${NAMES[stopped[0]]} is not answering`, `${NAMES[stopped[0]]} لا يستجيب`)
        : e.ready ? T('Up to date', 'الدرجات محدّثة') : T('Waiting for your answers', 'ينتظر أجوبتك');
    const {draws, off} = tasteRows();
    bars('#fp-liked', draws, g => g.draw, g => `${g.draw}%`);
    bars('#fp-disliked', off, g => g.gap, g => `+${g.gap}`);
    const share = Math.min(100, Math.round(judged() * 100 / e.sure));
    const ring = $('#fp-ring');
    ring.style.setProperty('--fp-value', share);
    ring.replaceChildren(el('b', '', num(judged())), el('small', '', T(`of ${e.sure} verdicts`, `من ${e.sure} حكمًا`)));
    $('#fp-metrics').replaceChildren(...[[T('Titles with a fit', 'أعمال لها درجة'), num(e.scored)], [T('70 and above', '70 فأعلى'), num(e.above)],
        [T('How dependable', 'الدقة'), e.ready ? ({rough: T('Rough', 'أولية'), fair: T('Fair', 'متوسطة'), sure: T('Good', 'جيدة')})[e.trust] : '—'], [T('Anticipation', 'الترقّب'), e.ahead ? T('Working', 'يعمل') : T('Needs stories', 'ينتظر القصص')]].map(([label, value]) => {
        const row = el('div', 'fp-metric');
        row.append(el('span', '', label), el('b', '', value));
        return row;
    }));
    const marks = [7, 8, 9, 10], counts = marks.map(r => data.ratings[r]), top = Math.max(...counts, 1);
    $('#fp-histo').replaceChildren(...marks.map((mark, n) => {
        const column = el('div', 'fp-col'), track = el('div', 'fp-col-track'), bar = el('i');
        bar.style.height = `${Math.max(3, counts[n] * 82 / top)}%`;
        track.append(el('b', '', num(counts[n])), bar);
        column.append(track, el('span', '', `${mark}/10`));
        return column;
    }));
    const none = () => el('p', 'fp-empty', notYet());
    $('#fp-directors').replaceChildren(...(data.taste.directors.length ? data.taste.directors.map(d => el('span', 'fp-chip', d.name)) : [none()]));
    const best = data.library.loved.slice(0, 30).filter(w => w.rating >= 8 || !data.summary.average);
    $('#fp-best').replaceChildren(...(best.length ? best.map(w => { const chip = el('span', 'fp-chip gold', w.title); if (w.rating) chip.append(el('small', '', ` ${w.rating}`)); return chip; }) : [none()]));
    requestAnimationFrame(fitChips);
}

// ------------------------------------------------------------------------------------------------- the known titles
const FIVE = ['loved', 'okay', 'below', 'disliked', 'unseen'];
let knownIds = null;
const has = (item, query) => !query || `${item.title} ${item.year} ${item.directors.join(' ')} ${item.genres.join(' ')} ${item.genres.map(genre).join(' ')}`.toLowerCase().includes(query);
const isMedia = (item, media) => media === 'all' || (media === 'series') === isSeries(item);
function pickKnown() {
    const query = $('#known-search').value.trim().toLowerCase(), filter = $('#known-filter').value || 'open', media = $('#known-media').value || 'all';
    const said = data.answers;
    const list = known.filter(w => isMedia(w, media) && has(w, query) && (filter === 'all' || (filter === 'open' ? !said[w.const] : filter === 'done' ? said[w.const] : said[w.const] === filter)));
    if (filter !== 'open') list.sort((a, b) => filter === 'unseen' ? (b.score ?? -1) - (a.score ?? -1) : 0);
    knownIds = list.map(w => w.const);
    $('#known-rows').scrollTop = 0;
}
function knownCard(item) {
    const said = item.said;
    const five = FIVE.map(name => button((said === name ? '✓ ' : '') + shelf(name), `five five-${name}${said === name ? ' on' : ''}`, async b => {
        if (said === name) recent = '';
        await act(b, 'answer', {id: item.const, answer: said === name ? null : name});
    }, T(...HINT[name])));
    const node = card(item, {badge: item.score == null ? null : undefined, actions: five, look: said ? `said said-${said}` : ''});
    if (said === 'loved') {
        const row = el('div', 'alert-ratings');
        row.title = T('Optional', 'اختياري');
        row.append(el('span', '', T('Rating:', 'تقييمك:')));
        for (let n = 7; n <= 10; n++) row.append(button(String(n), `alert-rate${item.rating === n ? ' on' : ''}`, () => act(null, 'answer', {id: item.const, answer: 'loved', rating: item.rating === n ? null : n})));
        node.lastChild.append(row);
    }
    return node;
}
async function renderKnown() {
    const told = Object.keys(data.answers).length;
    $('#known-tab-count').textContent = `${num(told)}/500`;
    const [title, text] = teachWords();
    $('#teach-line').textContent = judged() >= data.engine.sure ? title : `${title} ${text}`;
    $('#teach-road').style.width = `${Math.min(100, judged() * 100 / data.engine.sure)}%`;
    if (!known) { known = (await api('known')).works; known.version = data.version; }
    if (known.version !== data.version) {
        const fresh = await api('known');
        known = fresh.works;
        known.version = data.version;
    }
    if (!knownIds) pickKnown();
    const rating = Object.fromEntries(data.library.loved.map(w => [w.const, w.rating]));
    const byId = new Map(known.map(w => [w.const, w]));
    const items = knownIds.map(id => ({...byId.get(id), want: undefined, forward: undefined, said: data.answers[id], rating: rating[id] ?? null}));
    fill($('#known-rows'), items, knownCard, T('Nothing here. Change the filter above.', 'لا شيء هنا. غيّر التصفية من الأعلى.'));
}

// -------------------------------------------------------------------------------------------------------------- add
const PLACES = ['loved', 'disliked', 'okay', 'below', 'ignored', 'watch'];
let chosen = null;
const destination = () => $('input[name=add-destination]:checked').value;
function syncDestination() {
    const to = destination();
    $('#add-rating-field').hidden = to !== 'loved';
    $('#add-destination-badge').textContent = shelf(to);
    $('#add-confirm-btn').textContent = T(`✓ Add to ${shelf(to)}`, `✓ إضافة إلى ${shelf(to)}`);
}
function addMessage(icon, heading, message, good = false) {
    chosen = null;
    $('#add-details-form').hidden = true;
    const root = $('#add-empty-state');
    root.hidden = false;
    root.classList.toggle('success', good);
    root.replaceChildren(el('span', '', icon), el('h2', '', heading), el('p', '', message));
}
function resultNote(found) {
    return found.why ? says({code: found.why, provider: 'omdb'}) : T('From the titles on this computer. Link OMDb to search for any other.', 'من الأعمال الموجودة على جهازك. اربط OMDb للبحث عن أي عمل آخر.');
}
async function searchAdd(event) {
    event.preventDefault();
    const root = $('#add-search-results');
    const found = await press($('.add-search-btn'), () => api('search', {title: $('#add-search-title').value, year: $('#add-search-year').value}), T('Searching…', 'جارٍ البحث…'));
    if (!found) return;
    root.replaceChildren(...(found.results.length ? found.results.map(item => {
        const row = button('', 'add-result-card', () => openWork(item, row));
        const copy = el('span', 'add-result-copy');
        copy.append(el('b', '', item.title), el('small', '', `${item.year || '—'} · ${kind(item)}`));
        row.append(el('span', 'add-result-icon', isSeries(item) ? '📺' : '🎬'), copy, el('span', 'add-result-arrow', T('→', '←')));
        return row;
    }) : [el('p', 'add-error-text', T('No match. Try its original name, or leave the year out.', 'لم يظهر عمل مطابق. جرّب الاسم الأصلي أو احذف سنة الإصدار.'))]));
    if (found.only) root.append(el('p', '', resultNote(found)));
}
async function openWork(item, row) {
    $$('.add-result-card').forEach(node => node.classList.toggle('active', node === row));
    addMessage('⏳', T('Getting its facts', 'جارٍ جلب البيانات'), T('A moment.', 'لحظات.'));
    try {
        const {work} = await api('work', {id: item.const});
        chosen = work;
        $('#add-empty-state').hidden = true;
        $('#add-details-form').hidden = false;
        $('#add-preview-heading').textContent = work.title;
        $('#add-imdb-id').textContent = work.const;
        $('#add-poster').replaceChildren(poster(work));
        const rows = [[T('Kind', 'النوع'), kind(work)], [T('Year', 'السنة'), work.year], [T('Genres', 'التصنيفات'), work.genres.map(genre).join(comma())], [T('Length', 'المدة'), work.runtime ? T(`${work.runtime} min`, `${work.runtime} دقيقة`) : ''],
            [T('Director', 'الإخراج'), work.directors.slice(0, 3).join(comma())], [T('Writers', 'الكتابة'), work.writers.join(comma())], [T('Cast', 'التمثيل'), work.actors.join(comma())],
            ['IMDb', work.imdb ? `${work.imdb.toFixed(1)} · ${compact(work.votes)}` : ''], [T('Critics', 'النقاد'), work.critics ? `${work.critics}/100` : ''], [T('Released', 'الإصدار'), work.released], [T('Country', 'البلد'), work.country], [T('In your lists', 'في قوائمك'), work.at ? shelf(work.at) : '']];
        $('#add-facts').replaceChildren(...rows.filter(r => r[1]).flatMap(([label, value]) => { const one = el('div'); one.append(el('dt', '', label), el('dd', '', value)); return [one]; }));
        $('#add-plot').textContent = work.plot;
        syncDestination();
    } catch (error) { addMessage('⚠️', T('Its facts did not arrive', 'تعذر جلب البيانات'), says(error)); }
}
async function addChosen(event) {
    event.preventDefault();
    if (!chosen) return;
    const to = destination(), rating = $('#add-rating').value, work = chosen;
    if (to === 'loved' && !rating) { toast(ERRORS.rating(), 'error'); $('#add-rating').focus(); return; }
    const send = move => api('add', {id: work.const, to, rating: rating || null, move});
    let told;
    try { told = await send(false); } catch (error) {
        if (error.code !== 'duplicate') { toast(says(error), 'error'); return; }
        const said = await ask({icon: '↔', title: T('It is in another list', 'العمل موجود في قائمة أخرى'), confirm: T(`Move to ${shelf(to)}`, `نقل إلى ${shelf(to)}`),
            text: T(`«${work.title}» is in «${shelf(error.at)}». Move it to «${shelf(to)}»?`, `«${work.title}» موجود في «${shelf(error.at)}». هل تنقله إلى «${shelf(to)}»؟`)});
        if (!said) return;
        told = await press(null, () => send(true));
        if (!told) return;
    }
    recent = work.const;
    take(told);
    $('#add-search-form').reset();
    $('#add-search-results').replaceChildren();
    syncDestination();
    addMessage('✅', T('Added', 'تمت الإضافة'), T(`«${work.title}» is in «${shelf(to)}», and every fit is being worked out again.`, `«${work.title}» في «${shelf(to)}»، ويُعاد حساب كل الدرجات الآن.`), true);
}
function renderAdd() {
    const status = $('#omdb-status');
    status.textContent = data.linked.omdb ? T('OMDb is linked ✓', 'OMDb — متصل ✓') : T('OMDb is not linked', 'OMDb — يحتاج مفتاحًا');
    status.classList.toggle('ready', data.linked.omdb);
    $('#omdb-key-box').hidden = data.linked.omdb;
    renderKnown();
}

// -------------------------------------------------------------------------------------------------------------- fit
function donut(id, percent) {
    const root = $(id), known = percent != null, p = Math.max(0, Math.min(100, Math.round(percent || 0))), round = 2 * Math.PI * 44;
    root.classList.toggle('na', !known);
    root.innerHTML = `<svg viewBox="0 0 100 100" aria-hidden="true"><circle class="qs-track" cx="50" cy="50" r="44"></circle><circle class="qs-arc" cx="50" cy="50" r="44" stroke="hsl(${8 + 1.32 * p},66%,52%)" stroke-opacity="${known ? 1 : 0}" stroke-dasharray="${round}" stroke-dashoffset="${round}"></circle></svg>`;
    const middle = el('div', 'qs-num');
    middle.append(el('b', '', known ? String(p) : T('No data', 'لا بيانات')));
    root.append(middle);
    requestAnimationFrame(() => { $('.qs-arc', root).style.strokeDashoffset = known ? round * (1 - p / 100) : round; });
}
const verdict = s => s >= 80 ? T('Very close to your taste', 'قريب جدًا من ذوقك') : s >= 70 ? T('Close to your taste', 'قريب من ذوقك') : s >= 50 ? T('It could go either way', 'محتمل، بين بين') : s >= 35 ? T('Far from your taste', 'بعيد عن ذوقك') : T('Very far from your taste', 'بعيد جدًا عن ذوقك');
async function searchFit(event) {
    event.preventDefault();
    const root = $('#discovery-results');
    const found = await press($('#discovery-search-button'), () => api('search', {title: $('#discovery-search-title').value, year: $('#discovery-search-year').value}), T('Searching…', 'جارٍ البحث…'));
    if (!found) return;
    root.hidden = false;
    root.replaceChildren(...(found.results.length ? found.results.map(item => {
        const row = button('', 'discovery-result', () => analyze(item.const, row));
        const text = el('span');
        text.append(el('b', '', item.title), el('small', '', `${item.year || '—'} · ${kind(item)}`));
        row.append(poster(item), text, el('span', '', T('Work it out →', 'احسب ←')));
        return row;
    }) : [el('p', '', T('No match. Try its original name, or leave the year out.', 'لم تظهر نتائج مطابقة. جرّب الاسم الأصلي أو غيّر سنة الإصدار.'))]));
    if (found.only) root.append(el('p', '', resultNote(found)));
}
let analysed = null;
async function analyze(id, row) {
    const told = await press(row, () => api('analyze', {id}), T('Working it out…', 'جارٍ التحليل…'));
    if (!told) return;
    analysed = told;
    $('#discovery-results').hidden = true;
    if (view !== 'predict') go('predict');
    renderFit();
}
function renderFit() {
    if (!analysed) return;
    const {work, why, lenses, ahead, ready, trust} = analysed;
    $('#discovery-empty').hidden = true;
    $('#discovery-analysis').hidden = $('#qs-context').hidden = false;
    $('#composite-score').textContent = work.score ?? '—';
    $('#analysis-title').textContent = work.title;
    $('#analysis-meta').textContent = [work.year, work.genres.slice(0, 3).map(genre).join(comma()), work.runtime ? T(`${work.runtime} min`, `${work.runtime} دقيقة`) : ''].filter(Boolean).join(' · ');
    $('#analysis-verdict').textContent = ready ? verdict(work.score) : T('Not worked out yet', 'لم يُحسب بعد');
    $('#analysis-confidence').textContent = ready ? ({rough: T('a rough guess: few answers so far', 'تقدير أولي: الأجوبة قليلة'), fair: T('fairly dependable', 'دقة متوسطة'), sure: T('dependable', 'دقة جيدة')})[trust] : T('needs five titles you liked', 'يلزم خمسة أعمال أعجبتك');
    $('#analysis-actions').replaceChildren(button(T('Add it', 'أضفه'), '', () => { go('add', 'search'); openWork(work); }));
    const chip = (text, title) => { const n = el('span', 'qs-chip', text); if (title) n.title = title; return n; };
    const ref = (name, text) => { const n = el('span', 'qs-ref'); n.append(el('b', '', name), ` · ${text}`); return n; };
    const none = T('Nothing known for it yet.', 'لا بيانات لهذه العدسة بعد.');
    donut('#donut-ahead', ahead.score);
    $('#detail-ahead').textContent = ahead.score != null ? T('Would you choose to watch it, from its story alone. 50 is the border. It never enters the fit.', 'هل ستختار مشاهدته، من قصته وحدها. والحد 50. ولا يدخل في مدى القابلية.')
        : !ahead.plot ? T('It reads the story, which arrives once OMDb is linked.', 'تقرأ القصة، وتصل بعد ربط OMDb.')
        : ahead.chosen ? T('It needs the other side too: mark ten titles «Not for me».', 'تحتاج الطرف الآخر أيضًا: علّم عشرة أعمال «لا يهمني».') : T('It starts after ten stories you chose to watch or marked «Looking forward».', 'تبدأ بعد عشر قصص اخترت مشاهدتها أو علّمتها «أترقبه».');
    $('#extra-ahead').replaceChildren(...(ahead.score != null && !ahead.own ? [chip(T('Mark some titles «Not for me» to sharpen it', 'علّم بعض الأعمال «لا يهمني» لتزداد دقتها'))] : []));
    const w = lenses.words, n = lenses.near, g = lenses.genres, p = lenses.people;
    donut('#donut-words', w?.percent);
    $('#detail-words').textContent = w ? T('How its story words sit among everything known here.', 'موقع كلمات قصته بين كل الأعمال المعروفة هنا.') : T('It reads the story, which arrives once OMDb is linked.', 'تقرأ القصة، وتصل بعد ربط OMDb.');
    $('#extra-words').replaceChildren(...(w ? [...w.pull.map(x => chip(`+ ${x}`, T('Draws you', 'تجذبك'))), ...w.push.map(x => chip(`− ${x}`, T('Puts you off', 'تنفّرك')))] : []));
    donut('#donut-near', n?.percent);
    $('#detail-near').textContent = n ? (n.plot ? T('The closest stories among yours: liked against disliked.', 'أقرب القصص إليه في مكتبتك: ما أعجبك مقابل ما لم يعجبك.') : T('The closest of your titles by kind. The story itself is not here yet.', 'أقرب أعمالك إليه بنوعه، والقصة نفسها لم تصل بعد.')) : none;
    $('#extra-near').replaceChildren(...(n ? [...n.loved.slice(0, 2).map(x => ref(x, T('liked', 'أعجبك'))), ...n.disliked.slice(0, 1).map(x => ref(x, T('disliked', 'لم يعجبك')))] : []));
    donut('#donut-genres', g?.percent);
    $('#detail-genres').textContent = g ? T('How often each of its genres ended up liked.', 'كم مرة انتهى كل نوع من أنواعه إلى «أعجبني».') : none;
    $('#extra-genres').replaceChildren(...(g?.each || []).slice(0, 4).map(one => {
        const row = el('div', `qs-gbar${one.of ? '' : ' unknown'}`), track = el('div', 'track');
        if (one.of) { const part = el('div', 'fill'); part.style.width = `${one.percent}%`; part.style.background = `hsl(${8 + 1.32 * one.percent},66%,52%)`; track.append(part); }
        row.append(el('span', '', genre(one.name)), track, el('i', '', one.of ? `${one.percent}%` : T('new', 'جديد')));
        return row;
    }));
    donut('#donut-people', p?.percent);
    $('#detail-people').textContent = p ? T('Your record with its director, writers and cast.', 'سجلّك مع مخرجه وكتّابه وممثليه.') : T('None of its people are in your library yet.', 'لا أحد من صنّاعه في مكتبتك بعد.');
    $('#extra-people').replaceChildren(...(p?.each || []).map(one => ref(one.name, T(`liked ${one.loved} of ${one.of}`, `أعجبك ${one.loved} من ${one.of}`))));
    void why;
}

// ------------------------------------------------------------------------------------------------ watch list, wanted
const STAND = {complete: ['Full season', 'موسم مكتمل'], running: ['On the air now', 'يُعرض الآن'], upcoming: ['Not started yet', 'لم يبدأ بعد'], available: ['On your platforms', 'على المنصات'],
    cinema: ['In cinemas', 'في السينما'], elsewhere: ['To rent or buy, or not online', 'للإيجار أو الشراء، أو ليس على المنصات'], 'upcoming-film': ['Not out yet', 'لم يصدر بعد'], pending: ['Not checked yet', 'لم يُفحص بعد']};
const placesFlag = item => item.where?.length ? [flag(`▶ ${item.where.slice(0, 3).join(comma())}`)] : item.sold?.length ? [flag(T(`Rent or buy: ${item.sold.join(', ')}`, `إيجار أو شراء: ${item.sold.join('، ')}`))] : [];
function watchCard(item) {
    return card(item, {note: reasons(item.why), look: item.score == null ? 'review' : '', flags: [...(item.want ? [flag(T('★ In Watchlist', '★ أرغب بمشاهدته'), 'want')] : []), ...aheadFlag(item), ...placesFlag(item)],
        actions: [...judgeButtons(item), wantButton(item), forwardButton(item, 'watch'), ignoreButton(item)]});
}
const SORTS = {score: (a, b) => (b.score ?? -1) - (a.score ?? -1), low: (a, b) => (a.score ?? 101) - (b.score ?? 101), title: (a, b) => a.title.localeCompare(b.title), year: (a, b) => b.year - a.year || (b.score ?? -1) - (a.score ?? -1), imdb: (a, b) => (b.imdb || 0) - (a.imdb || 0)};
const band = item => item.score == null ? 'none' : item.score < 50 ? 'low' : String(Math.min(90, Math.floor(item.score / 10) * 10));
function options(select, rows, value) {
    const keep = value ?? select.value;
    select.replaceChildren(...rows.map(([key, text]) => new Option(text, key)));
    select.value = rows.some(r => r[0] === keep) ? keep : rows[0][0];
}
const MEDIA = () => [['all', T('Films and series', 'أفلام ومسلسلات')], ['movie', T('Films', 'أفلام')], ['series', T('Series', 'مسلسلات')]];
function renderWatchlist() {
    const rows = data.watch, count = b => rows.filter(w => band(w) === b).length;
    options($('#watch-filter'), [['all', T(`Every fit (${rows.length})`, `كل الدرجات (${rows.length})`)], ...[['90', T('90 and above', '90 فأعلى')], ['80', '80–89'], ['70', '70–79'], ['60', '60–69'], ['50', '50–59'], ['low', T('Under 50', 'أقل من 50')], ['none', T('Not worked out yet', 'لم يُحسب بعد')]]
        .filter(([b]) => count(b)).map(([b, text]) => [b, `${text} (${count(b)})`])]);
    $('#watch-tab-count').textContent = num(rows.length);
    const query = $('#watch-search').value.trim().toLowerCase(), want = $('#watch-filter').value;
    fill($('#watchlist-rows'), rows.filter(w => (want === 'all' || band(w) === want) && has(w, query)).sort(SORTS[$('#watch-sort').value] || SORTS.score), watchCard,
        rows.length ? T('Nothing matches.', 'لا توجد أعمال مطابقة.') : empty(T('Nothing to watch yet. Answer «Not watched» about the known titles, search for a title, or import your IMDb list.', 'لا شيء هنا بعد. أجب بـ«لم أشاهده» عن الأعمال المعروفة، أو ابحث عن عمل، أو استورد قائمتك من IMDb.'), 'add', 'known', T('Known titles', 'الأعمال المعروفة')));
    $('#forward-tab-count').textContent = data.forward.length ? num(data.forward.length) : '';
    fill($('#forward-rows'), data.forward, item => card(item, {flags: [flag(T(`Since ${item.on}`, `ترقبته منذ ${item.on}`), 'want'), flag(T(`In «${shelf(item.at)}»`, `في «${shelf(item.at)}»`)), ...aheadFlag(item)], actions: [forwardButton(item, 'watch')]}),
        T('Nothing yet. Press «🔭 Looking forward» on any title.', 'لا شيء بعد. اضغط «🔭 أترقبه» على أي عمل.'));
}
function empty(text, to, tab, label) {
    const node = el('div', 'empty-row');
    node.append(el('p', '', text), button(label, 'watch-batch-btn', () => go(to, tab)));
    return node;
}
const STANDS = [['complete', '📺', ['Series with a full season', 'مسلسلات اكتملت'], ['Watch them in one go', 'مواسمها مكتملة، فتُشاهد دفعة واحدة']], ['running', '⏳', ['Series on the air', 'مسلسلات جارية'], ['Waiting for the season to end', 'تنتظر اكتمال موسمها']],
    ['upcoming', '🗓️', ['Series not started', 'مسلسلات لم تبدأ'], ['Announced, with no episode out yet', 'أُعلنت ولم تُعرض حلقتها الأولى بعد']], ['available', '🎬', ['Films on the platforms', 'أفلام بالمنصات'], ['In your country, now', 'تُشاهد الآن في بلدك']],
    ['cinema', '🎟️', ['Films in cinemas', 'أفلام بالسينما'], ['Not on the platforms yet', 'لم تصل إلى المنصات بعد']], ['elsewhere', '🔍', ['Films not on the platforms', 'أفلام ليست على المنصات'], ['To rent or buy, or not online', 'للإيجار أو الشراء، أو ليست على الإنترنت']],
    ['upcoming-film', '🗓️', ['Films not out yet', 'أفلام لم تصدر'], ['Waiting for their day', 'تنتظر يوم صدورها']], ['pending', '…', ['Not checked yet', 'لم تُفحص جاهزيتها بعد'], ['Needs TMDb linked', 'تحتاج ربط TMDb']]];
function renderWanted() {
    const root = $('#wanted-rows'), rows = data.wanted, at = root.scrollTop;
    if (!rows.length) { fill(root, [], null, T('Nothing yet. Press «☆ I want to watch it» on any title.', 'لم تعلّم شيئًا بعد. اضغط «☆ أرغب بمشاهدته» على أي عمل.')); return; }
    root.replaceChildren(...STANDS.flatMap(([name, icon, title, hint]) => {
        const own = rows.filter(w => w.stand === name).sort(SORTS.score);
        if (!own.length) return [];
        const head = el('div', 'readiness-head');
        head.append(el('h2', '', `${icon} ${T(...title)} · ${own.length}`), el('small', '', T(...hint)));
        return [head, ...own.map(item => card(item, {note: reasons(item.why), flags: [flag(T(...STAND[name]) + (item.next ? ` · ${item.next}` : name === 'upcoming-film' && item.date ? ` · ${item.date}` : ''), 'ready'), ...placesFlag(item)], actions: [wantButton(item), ...judgeButtons(item)]}))];
    }));
    root.scrollTop = at;
}

// -------------------------------------------------------------------------------------------------------------- new
let newTab = 'picked';
const PROOF = {critics: ['Critics', 'النقاد'], audience: ['Audience', 'الجمهور'], boxoffice: ['Box office', 'شباك التذاكر']};
function left(day) {
    const days = Math.ceil((new Date(`${day}T00:00`) - new Date()) / 864e5);
    return days <= 0 ? T('today', 'اليوم') : days === 1 ? T('tomorrow', 'غدًا') : lang === 'en' ? `in ${days} days` : days === 2 ? 'بعد يومين' : `بعد ${days} ${days <= 10 ? 'أيام' : 'يومًا'}`;
}
function newCard(item) {
    const flags = [], series = isSeries(item) || item.media === 'tv';
    if (item.soon) {
        const day = item.mine ? item.next : item.date, season = item.mine && item.nextSeason ? T(`Season ${item.nextSeason} · `, `الموسم ${item.nextSeason} · `) : '';
        flags.push(flag(day ? `${season}${day} · ${left(day)}` : season + T('no date yet', 'بلا موعد بعد'), 'season'));
        if (item.budget) flags.push(flag(T(`💰 Cost ${compact(item.budget)}$`, `💰 التكلفة ${num(item.budget / 1e6)} مليون دولار`)));
    } else if (series && item.season) flags.push(flag(T(`Season ${item.season} · `, `الموسم ${item.season} · `) + (item.running ? T(`${item.aired} of ${item.episodes || '?'} out`, `عُرض ${item.aired} من ${item.episodes || '؟'}`) : T('all out', 'نزل كاملًا')), 'season'));
    else if (item.cinema) flags.push(flag(T(`🎟️ In cinemas since ${item.date || '—'}`, `🎟️ في السينما منذ ${item.date || '—'}`), 'cinema'));
    if (item.mine) flags.push(flag(T(`♥ You marked it «${shelf(item.mine)}»`, `♥ مسلسل في «${shelf(item.mine)}»`), 'want'));
    flags.push(...aheadFlag(item), ...placesFlag(item), ...item.proof.map(p => flag(T(...PROOF[p]), 'proof')));
    return card(item, {badge: item.soon && item.score == null ? null : undefined, flags, actions: item.mine ? [forwardButton(item, 'new')] : [wantButton(item), forwardButton(item, 'new'), ignoreButton(item), ...(item.soon ? [] : [button(T('Watched it', 'شاهدته'), '', () => { go('add', 'search'); openWork(item); })])]});
}
function renderNew() {
    const n = data.new, badge = $('#newworks-nav-count');
    badge.hidden = !n.picked.length;
    badge.textContent = n.picked.length;
    for (const name of ['picked', 'watching', 'soon']) $(`#newworks-${name}-count`).textContent = n[name].length ? num(n[name].length) : '';
    $$('[data-newworks-tab]').forEach(tab => tab.classList.toggle('active', tab.dataset.newworksTab === newTab));
    const unlinked = ['omdb', 'tmdb'].filter(p => !data.linked[p]);
    $('#newworks-line').textContent = data.scanning ? T('Looking for what is new. This takes a minute or two…', 'يبحث عن الجديد، ويستغرق دقيقة أو دقيقتين…')
        : n.at ? T(`Last scan ${n.at.replace('T', ' ')}. It repeats by itself every day.`, `آخر مسح ${n.at.replace('T', ' ')}، ويتكرر وحده كل يوم.`) : T('Films in cinemas and on the platforms, and seasons on the air now.', 'أفلام السينما والمنصات، ومواسم تُعرض الآن.');
    const scan = $('#newworks-scan');
    scan.disabled = data.scanning || unlinked.length > 0;
    const query = $('#newworks-search').value.trim().toLowerCase(), media = $('#newworks-media').value || 'all';
    fill($('#newworks-rows'), n[newTab].filter(w => isMedia(w, media) && has(w, query)), newCard,
        unlinked.length ? empty(T(`What is new comes from TMDb, and its facts from OMDb. Link ${unlinked.map(p => NAMES[p]).join(' and ')}, both free.`, `الأعمال الجديدة تأتي من TMDb وبياناتها من OMDb. اربط ${unlinked.map(p => NAMES[p]).join(' و')}، وكلاهما مجاني.`), 'settings', null, T('Link now', 'اربط الآن'))
            : n.at ? T('Nothing here now.', 'لا شيء هنا الآن.') : T('The first scan starts by itself, or press «Scan now».', 'يبدأ المسح الأول وحده، أو اضغط «امسح الآن».'));
}

// ------------------------------------------------------------------------------------------------ library and archive
const PARTS = [['loved', '✓', 'liked', ['Titles you liked', 'أعمال أعجبتني']], ['okay', '✔', 'watched', ['Okay', 'مقبول']], ['below', '◉', 'watched', ['Below par', 'دون المستوى']], ['disliked', '×', 'disliked', ['Titles you disliked', 'أعمال لم تعجبني']]];
function libraryCard(item) {
    const badge = el('div', `library-verdict ${LOOK[item.shelf]}`, item.rating ? `${item.rating}/10` : shelf(item.shelf));
    badge.append(el('small', '', item.rating ? T('your rating', 'تقييمك') : T('your verdict', 'قرارك')));
    const back = button(T('Return to To Watch', 'أعده إلى قائمة المشاهدة'), '', async () => {
        const said = item.shelf === 'ignored' || await ask({icon: '↩', title: T('Return it to To Watch?', 'تعيده إلى قائمة المشاهدة؟'), confirm: T('Return it', 'أعده'), text: T(`«${item.title}» leaves your library${item.rating ? ' and its rating is erased' : ''}.`, `يخرج «${item.title}» من مكتبتك${item.rating ? ' ويُمحى تقييمه' : ''}.`)});
        if (said) act(null, 'restore', {id: item.const}, T(`«${item.title}» is back in To Watch.`, `عاد «${item.title}» إلى قائمة المشاهدة.`));
    });
    const node = card(item, {badge, look: `library-card ${LOOK[item.shelf]}${recent === item.const ? ' recent' : ''}`,
        flags: [...(item.shelf === 'ignored' ? [flag(T('Teaches the anticipation', 'يعلّم عدسة الترقّب'))] : item.score != null ? [flag(T(`Fit ${item.score}`, `مدى القابلية ${item.score}`))] : []), ...(item.on ? [flag(item.on)] : [])],
        actions: [back, ...(item.shelf === 'ignored' ? [] : [forwardButton(item, 'library')])]});
    return node;
}
function jump(name) { $(`#library-${name}`).scrollIntoView({behavior: 'smooth', block: 'start'}); }
function renderLibrary() {
    $('#library-jump').replaceChildren(...PARTS.map(([name, , look]) => { const b = button(shelf(name) + ' ', look, () => jump(name)); b.append(el('b', '', num(data.library[name].length))); return b; }));
    const root = $('#library-scroll');
    if (!root.childElementCount || root.dataset.lang !== lang) {
        root.dataset.lang = lang;
        root.replaceChildren(...PARTS.map(([name, icon, look, title], n) => {
            const part = el('section', `library-group ${look}`), head = el('div', 'library-section-head'), line = el('div');
            part.id = `library-${name}`;
            line.append(el('span', '', icon), el('h2', '', T(...title)), el('small'));
            const next = PARTS[(n + 1) % 4][0];
            head.append(line, button(n === 3 ? T(`Back to ${shelf(next)} ↑`, `العودة إلى ${shelf(next)} ↑`) : T(`Go to ${shelf(next)} ↓`, `انتقل إلى ${shelf(next)} ↓`), '', () => jump(next)));
            part.append(head, el('div', 'library-rows'));
            return part;
        }));
    }
    const query = $('#library-search').value.trim().toLowerCase(), sort = SORTS[$('#library-sort').value];
    PARTS.forEach(([name]) => {
        const part = $(`#library-${name}`), rows = data.library[name].filter(w => has(w, query)).map(w => ({...w, shelf: name, fresh: recent === w.const}));
        if (sort) rows.sort(sort);
        $('small', part).textContent = lang === 'en' ? `${num(rows.length)} ${rows.length === 1 ? 'title' : 'titles'}` : `${num(rows.length)} عمل`;
        fill($('.library-rows', part), rows, libraryCard, T('Nothing here yet.', 'لا شيء هنا بعد.'));
    });
    const waited = new Set(data.forward.map(w => w.const)), count = name => data.library[name].filter(w => waited.has(w.const)).length;
    $('#library-study').textContent = waited.size ? T(`🔭 Looked forward to: liked ${count('loved')} · disliked ${count('disliked')}`, `🔭 أترقبه: أعجبني ${count('loved')} · لم يعجبني ${count('disliked')}`) : T('What you watched and what you thought of it.', 'ما شاهدته ورأيك فيه.');
}
function renderArchive() {
    $('#archive-tab-count').textContent = num(data.archive.length);
    const query = $('#archive-search').value.trim().toLowerCase(), media = $('#archive-media').value || 'all';
    fill($('#archive-rows'), data.archive.filter(w => isMedia(w, media) && has(w, query)).sort(SORTS[$('#archive-sort').value] || SORTS.score), item => card(item, {flags: [...aheadFlag(item), ...placesFlag(item)], actions: [
        button(T('Add to To Watch', 'أضف إلى قائمة المشاهدة'), 'add', b => act(b, 'restore', {id: item.const}), T('It stays there whatever its fit', 'يبقى فيها مهما كانت درجته')), wantButton(item), ...judgeButtons(item).slice(1), ignoreButton(item)]}),
        data.archive.length ? T('Nothing matches.', 'لا توجد أعمال مطابقة.') : T('Empty. What you have not watched with a fit under 60 waits here.', 'فارغ. ينتظر هنا ما لم تشاهده ومدى قابليته دون 60.'));
    const gone = data.library.ignored.map(w => ({...w, shelf: 'ignored'}));
    $('#ignored-tab-count').textContent = gone.length ? num(gone.length) : '';
    fill($('#ignored-rows'), gone, libraryCard, T('Nothing in «Not for me» yet.', 'لا شيء في «لا يهمني» بعد.'));
}

// ------------------------------------------------------------------------------------------------------------ taste
function renderTaste() {
    const chips = (q, rows) => $(q).replaceChildren(...(rows.length ? rows.map(text => el('span', 'chip', text)) : [el('p', 'fp-empty', notYet())]));
    $('#taste-trust').textContent = data.engine.ready ? trustText() : T('Waiting for your answers', 'ينتظر أجوبتك');
    chips('#taste-records', ['loved', 'okay', 'below', 'disliked', 'ignored'].map(name => `${shelf(name)}: ${num(data.summary[name])}`));
    chips('#taste-bands', data.engine.ready ? [90, 80, 70, 60, 50, 40, 30, 20, 10, 0].map(b => `${b === 90 ? T('90 and above', '90 فأعلى') : `${b}–${b + 9}`}: ${num(data.engine.bands[b])}`) : []);
    const draw = (q, field) => {
        const rows = data.taste.genres.filter(g => g[field]).sort((a, b) => b[field] - a[field]).slice(0, 7), max = Math.max(...rows.map(g => g[field]), 1);
        $(q).replaceChildren(...(rows.length ? rows.map(g => {
            const row = el('div', 'bar-row'), track = el('div', 'bar-track'), part = el('div', 'bar-fill');
            part.style.width = `${Math.max(7, g[field] * 100 / max)}%`;
            track.append(part);
            row.append(el('span', '', genre(g.name)), track, el('b', '', num(g[field])));
            return row;
        }) : [el('p', 'fp-empty', notYet())]));
    };
    draw('#taste-liked', 'loved');
    draw('#taste-disliked', 'disliked');
    chips('#taste-best', data.library.loved.filter(w => w.rating >= 9).slice(0, 14).map(w => `${w.title} · ${w.rating}/10`));
    chips('#taste-directors', data.taste.directors.map(d => `${d.name} ${d.loved}/${d.of}`));
}

// --------------------------------------------------------------------------------------------------------- settings
const KEY_WORDS = {
    omdb: {what: ['Any film or series: its facts, ratings and story.', 'أي فيلم أو مسلسل: بياناته وتقييماته وقصته.'],
        steps: [['Press the button. On their page choose FREE, and write your e-mail and name.', 'اضغط الزر. في صفحتهم اختر FREE واكتب بريدك واسمك.'], ['Open their e-mail, and press its second link to switch the key on.', 'افتح رسالتهم، واضغط الرابط الثاني فيها لتفعيل المفتاح.'], ['Copy the key from the e-mail and paste it here.', 'انسخ المفتاح من الرسالة وألصقه هنا.']], limit: ['Free: 1,000 titles a day', 'مجاني: 1,000 عمل يوميًا']},
    tmdb: {what: ['Posters, where to watch, and what is new and coming.', 'البوسترات، ومنصات المشاهدة، والجديد والقادم.'],
        steps: [['Press the button, and sign in or make a free account.', 'اضغط الزر، وسجّل الدخول أو أنشئ حسابًا مجانيًا.'], ['Ask for a key for personal use. It is given at once.', 'اطلب مفتاحًا للاستخدام الشخصي، ويصلك فورًا.'], ['Copy «API Key» and paste it here.', 'انسخ «API Key» وألصقه هنا.']], limit: ['Free for personal use', 'مجاني للاستخدام الشخصي']}};
function renderSettings() {
    for (const provider of ['omdb', 'tmdb']) {
        const root = $(`[data-provider=${provider}]`), on = data.linked[provider], bad = data.refused[provider], sign = `${lang}${on}${bad}`;
        if (root.dataset.sign === sign) continue;
        root.dataset.sign = sign;
        root.classList.toggle('linked', on);
        const words = KEY_WORDS[provider], head = el('div', 'key-head'), name = el('div');
        name.append(el('h2', '', NAMES[provider]), el('small', '', T(...words.what)));
        head.append(el('span', 'key-mark', on ? '✓' : provider === 'omdb' ? '1' : '2'), name, el('span', `method-pill${on && !bad ? ' ready' : ''}`, on ? (bad ? says({code: bad, provider}) : T('Linked', 'تم الربط')) : T(...words.limit)));
        root.replaceChildren(head);
        if (on) {
            const row = el('div', 'key-row');
            row.append(el('span', 'key-note', T('The key is kept safely by this computer, and is never shown again.', 'المفتاح محفوظ في خزنة الجهاز، ولا يُعرض مرة أخرى.')), button(T('Unlink', 'فك الربط'), 'watch-batch-btn ghost', b => act(b, 'link', {provider, key: ''})));
            root.append(row);
            continue;
        }
        const steps = el('ol', 'key-steps');
        steps.append(...words.steps.map(s => el('li', '', T(...s))));
        const row = el('form', 'key-row'), input = el('input'), get = el('a', 'primary-btn', T(`Get my free ${NAMES[provider]} key`, `احصل على مفتاح ${NAMES[provider]} المجاني`));
        get.href = data.app.getKey[provider];
        get.target = '_blank';
        input.type = 'password';
        input.autocomplete = 'off';
        input.placeholder = T('Paste the key here', 'ألصق المفتاح هنا');
        input.setAttribute('aria-label', `${NAMES[provider]}`);
        const save = el('button', 'watch-batch-btn', T('Link', 'اربط'));
        row.append(get, input, save);
        const link = () => input.value.trim() && act(save, 'link', {provider, key: input.value}, T(`${NAMES[provider]} is linked ✓`, `تم ربط ${NAMES[provider]} ✓`));
        row.addEventListener('submit', event => { event.preventDefault(); link(); });
        input.addEventListener('paste', () => setTimeout(link));
        root.append(steps, row);
    }
    $('#set-lang').value = lang;
    const names = new Intl.DisplayNames([lang], {type: 'region'});
    const regions = 'AE AR AT AU BE BH BR CA CH CL CO CZ DE DK DZ EC EG ES FI FR GB GR HK HU ID IE IL IN IQ IT JO JP KE KR KW LB LY MA MX MY NG NL NO NZ OM PE PH PK PL PS PT QA RO SA SE SG TH TN TR TW UA US VE VN YE ZA'.split(' ').filter(r => r !== '');
    options($('#set-region'), [...new Set([...regions, data.settings.region])].map(r => [r, names.of(r)]).sort((a, b) => a[1].localeCompare(b[1], lang)), data.settings.region);
    $('#set-support').href = data.app.support;
    const about = $('#about'), line = (...parts) => { const p = el('p'); p.append(...parts); return p; };
    const link = (text, href) => { const a = el('a', '', text); a.href = href; a.target = '_blank'; return a; };
    about.replaceChildren(el('h2', '', T('About', 'عن التطبيق')), line(el('b', '', data.app.name), ` ${data.app.version}`),
        line(T('Keeps your library on this computer and your keys in its own vault. No account, no ads, no tracking.', 'يحفظ مكتبتك على هذا الجهاز ومفتاحيك في خزنته. بلا حساب ولا إعلانات ولا تتبع.')),
        line(T('Facts by ', 'البيانات من '), link('OMDb API', 'https://www.omdbapi.com/'), T(' under ', ' برخصة '), link('CC BY-NC 4.0', 'https://creativecommons.org/licenses/by-nc/4.0/'), '.'),
        line(link('TMDb', 'https://www.themoviedb.org/'), ': This product uses the TMDB API but is not endorsed or certified by TMDB. ', T('Where to watch by ', 'منصات المشاهدة من '), link('JustWatch', 'https://www.justwatch.com/'), '.'),
        line('Copyright (c) 2026 IbnKabed'));
}
let batch = null;
function openBatch() { batch = null; $('#batch-file').value = ''; ['#batch-summary', '#batch-results', '#batch-footer'].forEach(q => { $(q).hidden = true; }); $('#batch-modal').hidden = false; }
async function readBatch() {
    const file = $('#batch-file').files[0];
    if (!file) { toast(T('Choose the file first.', 'اختر الملف أولًا.'), 'error'); return; }
    const told = await press($('#batch-preview'), async () => api('batch', {text: await file.text()}), T('Reading…', 'جارٍ القراءة…'));
    if (!told) return;
    batch = told.batch;
    const look = {loved: 'keep', watch: 'review', disliked: 'reject'};
    $('#batch-summary').replaceChildren(...[...['loved', 'okay', 'below', 'disliked', 'watch'].map(n => [n, shelf(n)]), ['have', T('Already here', 'موجود')], ['skip', T('Not a film or series', 'ليس فيلمًا ولا مسلسلًا')]].filter(([n]) => told.summary[n]).map(([n, text]) => el('span', `batch-kpi ${look[n] || ''}`, `${text}: ${num(told.summary[n])}`)));
    const row = (cells, head) => { const r = el('div', `batch-result-row${head ? ' head' : ''}`); r.append(...cells); return r; };
    $('#batch-results').replaceChildren(row([T('Title', 'العمل'), T('Rating', 'التقييم'), T('Goes to', 'ينتقل إلى')].map(x => el('span', '', x)), true),
        ...told.rows.map(r => row([el('span', 'batch-work', `${r.title}${r.year ? ` · ${r.year}` : ''}`), el('span', '', r.rating ?? '—'), el('span', `batch-decision ${r.have ? 'duplicate' : look[r.to] || ''}`, r.have ? T('Already here', 'موجود') : shelf(r.to))])),
        ...(told.all > told.rows.length ? [el('div', 'empty-row', T(`The first 250 of ${num(told.all)}.`, `أول 250 من ${num(told.all)}.`))] : []));
    $('#batch-commit').textContent = told.add ? T(`Add ${num(told.add)}`, `إضافة ${num(told.add)}`) : T('Nothing new', 'لا جديد');
    $('#batch-commit').disabled = !told.add;
    ['#batch-summary', '#batch-results', '#batch-footer'].forEach(q => { $(q).hidden = false; });
}

// ------------------------------------------------------------------------------------------------------ the page itself
const DRAW = {home: renderHome, add: renderAdd, predict: renderFit, watchlist: renderWatchlist, wanted: renderWanted, newworks: renderNew, library: renderLibrary, archive: renderArchive, taste: renderTaste, settings: renderSettings};
function draw() {
    const wanted = $('#wanted-nav-count');
    wanted.hidden = !data.wanted.length;
    wanted.textContent = data.wanted.length;
    const fresh = $('#newworks-nav-count');
    fresh.hidden = !data.new.picked.length;
    fresh.textContent = data.new.picked.length;
    DRAW[view]();
}
function take(told) {
    const was = lang;
    data = told;
    lang = data.settings.lang;
    if (was !== lang || !document.body.dataset.ready) words();
    draw();
}
function tab(bar, name) {
    const page = bar.closest('.view');
    $$('.subtab', bar).forEach(one => one.classList.toggle('active', one.dataset.subtab === name));
    $$('[data-subtab-panel]', page).forEach(panel => { panel.hidden = panel.dataset.subtabPanel !== name; });
    $$('[data-for]', page).forEach(tool => { tool.hidden = tool.dataset.for !== name; });
}
function go(name, part) {
    view = name;
    $$('.view').forEach(page => page.classList.toggle('active', page.dataset.page === name));
    $$('[data-view]').forEach(link => link.classList.toggle('active', link.dataset.view === name));
    if (part) tab($(`[data-subtabs="${name}"]`), part);
    if (name === 'add') knownIds = null;
    draw();
}
function words() {
    document.body.dataset.ready = '1';
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr';
    document.title = T('Cinema Taste', 'الذائقة السينمائية');
    $$('[data-t]').forEach(node => { node.textContent = pair(node.dataset.t); });
    $$('[data-p]').forEach(node => { node.placeholder = pair(node.dataset.p); });
    $$('[data-h]').forEach(node => { node.title = pair(node.dataset.h); node.setAttribute('aria-label', pair(node.dataset.h)); });
    $$('[data-l]').forEach(node => node.setAttribute('aria-label', pair(node.dataset.l)));
    $$('.rating-select').forEach(select => options(select, [['', T('Choose', 'اختر التقييم')], ...[10, 9, 8, 7, 6, 5, 4, 3, 2, 1].map(n => [String(n), String(n)])]));
    const was = $('input[name=add-destination]:checked')?.value || 'loved';
    $('#add-destinations').replaceChildren(...PLACES.map(name => {
        const label = el('label'), input = el('input');
        input.type = 'radio'; input.name = 'add-destination'; input.value = name; input.defaultChecked = name === 'loved'; input.checked = name === was;
        input.addEventListener('change', syncDestination);
        if (HINT[name]) label.title = T(...HINT[name]);
        label.append(input, el('span', '', name === 'watch' ? T('I want to watch it', 'أريد مشاهدته') : shelf(name)));
        return label;
    }));
    options($('#known-filter'), [['open', T('Not answered', 'لم أجب عنها')], ['done', T('Answered', 'أجبت عنها')], ['unseen', T('Not watched, by fit', 'لم أشاهدها، بالدرجة')], ['all', T('All 500', 'كل الـ500')]]);
    ['#known-media', '#newworks-media', '#archive-media'].forEach(q => options($(q), MEDIA()));
    options($('#watch-sort'), [['score', T('Best first', 'الأعلى أولًا')], ['title', T('By name', 'حسب الاسم')], ['year', T('Newest', 'الأحدث إصدارًا')], ['imdb', T('IMDb rating', 'تقييم IMDb')]]);
    options($('#archive-sort'), [['score', T('Highest fit', 'الأعلى درجة')], ['low', T('Lowest fit', 'الأدنى درجة')], ['imdb', T('IMDb rating', 'تقييم IMDb')], ['year', T('Newest', 'الأحدث إصدارًا')]]);
    options($('#library-sort'), [['own', T('Your order', 'الترتيب الأصلي')], ['score', T('Highest fit', 'أعلى درجة')], ['low', T('Lowest fit', 'أقل درجة')], ['title', T('By name', 'حسب الاسم')]]);
    syncDestination();
    if (!chosen) addMessage('🎬', T('The title appears here', 'بيانات العمل ستظهر هنا'), T('Choose one of the results to look at it before you add it.', 'اختر نتيجة من البحث لمراجعتها قبل الاعتماد.'));
}
function bind() {
    $$('[data-subtabs]').forEach(bar => tab(bar, $('.subtab.active', bar).dataset.subtab));
    document.addEventListener('click', event => {
        const link = event.target.closest('a[target=_blank]');
        if (link) { event.preventDefault(); api('open', {url: link.href}).catch(() => {}); return; }
        const to = event.target.closest('[data-view],[data-open-view]');
        if (to) go(to.dataset.view || to.dataset.openView, to.dataset.openTab);
        const sub = event.target.closest('[data-subtab]');
        if (sub) tab(sub.closest('[data-subtabs]'), sub.dataset.subtab);
        const fresh = event.target.closest('[data-newworks-tab]');
        if (fresh) { newTab = fresh.dataset.newworksTab; $('#newworks-rows').scrollTop = 0; renderNew(); }
    });
    const on = (q, kind, work) => $$(q).forEach(node => node.addEventListener(kind, work));
    on('#known-search,#known-filter,#known-media', 'input', () => { pickKnown(); renderKnown(); });
    on('#watch-search,#watch-filter,#watch-sort', 'input', renderWatchlist);
    on('#newworks-search,#newworks-media', 'input', renderNew);
    on('#library-search,#library-sort', 'input', renderLibrary);
    on('#archive-search,#archive-media,#archive-sort', 'input', renderArchive);
    on('#add-search-form', 'submit', searchAdd);
    on('#add-details-form', 'submit', addChosen);
    on('#predict-from-add-btn', 'click', () => chosen && analyze(chosen.const, $('#predict-from-add-btn')));
    on('#discovery-search-form', 'submit', searchFit);
    on('#newworks-scan', 'click', async () => { data.scanning = true; renderNew(); const told = await press(null, () => api('scan')); take(told || await api('state')); });
    on('#ask-confirm', 'click', () => closeAsk(true));
    on('#ask-cancel', 'click', () => closeAsk(false));
    on('#open-batch-modal,#set-batch', 'click', openBatch);
    on('#batch-close', 'click', () => { $('#batch-modal').hidden = true; });
    on('#batch-preview', 'click', readBatch);
    on('#batch-commit', 'click', async () => { const told = await press($('#batch-commit'), () => api('batch_keep', {batch})); if (told) { $('#batch-modal').hidden = true; take(told); toast(T(`${num(told.added)} added.`, `أُضيف ${num(told.added)}.`), 'success'); } });
    on('#switch-lang', 'click', () => act(null, 'settings', {lang: lang === 'ar' ? 'en' : 'ar'}));
    on('#set-lang', 'change', event => act(null, 'settings', {lang: event.target.value}));
    on('#set-region', 'change', event => act(null, 'settings', {region: event.target.value}));
    on('#set-export', 'click', async event => {
        const told = await press(event.target, () => api('export'));
        if (!told) return;
        if (told.file) { const a = el('a'); a.href = URL.createObjectURL(new Blob([JSON.stringify(told.file)], {type: 'application/json'})); a.download = 'Cinema Taste.json'; a.click(); }
        if (told.file || told.saved) toast(T('Saved.', 'حُفظت النسخة.'), 'success');
    });
    on('#set-import', 'click', () => $('#set-import-file').click());
    on('#set-import-file', 'change', async event => {
        const file = event.target.files[0];
        event.target.value = '';
        if (!file) return;
        let saved;
        try { saved = JSON.parse(await file.text()); } catch (_) { toast(ERRORS.bad_file(), 'error'); return; }
        const said = await ask({icon: '⇪', title: T('Bring back this copy?', 'تسترجع هذه النسخة؟'), confirm: T('Replace', 'استبدال'), text: T('It takes the place of the library here now. The keys stay as they are.', 'تحل محل المكتبة الموجودة الآن. ويبقى المفتاحان كما هما.')});
        if (said) act(null, 'import', {file: saved}, T('The library is back.', 'استُرجعت المكتبة.'));
    });
    on('#set-wipe', 'click', async () => {
        const said = await ask({icon: '!', title: T('Delete everything?', 'تحذف كل شيء؟'), confirm: T('Delete all', 'حذف الكل'), text: T('Your whole library and both keys are deleted from this computer. This cannot be undone.', 'تُحذف مكتبتك كلها والمفتاحان من هذا الجهاز، ولا يمكن التراجع.')});
        if (said) { analysed = null; act(null, 'wipe', {}, T('Deleted.', 'حُذف كل شيء.')); }
    });
    addEventListener('keydown', event => { if (event.key === 'Escape') { if (!$('#ask-modal').hidden) closeAsk(false); else $('#batch-modal').hidden = true; } });
    addEventListener('resize', () => requestAnimationFrame(fitChips));
}
async function watch() {
    for (;;) {
        await new Promise(next => setTimeout(next, 1500));
        if (document.hidden || answering) continue;
        try {
            const now = await api('pulse');
            if (now.version !== data.version || now.learning !== data.learning || now.scanning !== data.scanning) take(await api('state'));
        } catch (_) { /* the app is closing, or comes back at the next turn */ }
    }
}
bind();
api('state').then(told => { take(told); watch(); });
})();
