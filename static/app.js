'use strict';
const $ = id => document.getElementById(id);
const PAGE_SIZE = 50;
let words = [], pool = [], studyPool = [], index = 0, mode = 'cards', question, answered = false, page = 0;
let state = {known: [], correct: 0, total: 0};
try {
  const saved = JSON.parse(localStorage.getItem('palabra-v1'));
  if (saved && Array.isArray(saved.known)) {
    state = {known: saved.known.filter(id => typeof id === 'string'), correct: Number(saved.correct) || 0, total: Number(saved.total) || 0};
  }
} catch (_) {}
const normalize = text => text.toLocaleLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');

function stats() {
  const known = new Set(state.known);
  const count = words.filter(word => known.has(word.id)).length;
  $('learned').textContent = count;
  $('remaining').textContent = words.length - count;
  $('accuracy').textContent = state.total ? Math.round(state.correct / state.total * 100) + '%' : '—';
  $('progress').max = words.length;
  $('progress').value = count;
  $('progress-label').textContent = `Твой словарный запас · ${count} / ${words.length}`;
}
let account = null, csrfToken = '', progressVersion = 0, syncBlocked = false;
let syncQueue = Promise.resolve(), pendingSaves = 0;
window.addEventListener('beforeunload', event => {
  if (account && pendingSaves) { event.preventDefault(); event.returnValue = ''; }
});
const initialControls = document.querySelectorAll('.tabs button, #category, #reveal, #next, #speak, #quiz-speak, #quiz-next, #search, #reset');
initialControls.forEach(control => control.disabled = true);
function learningDisabled(disabled) {
  document.querySelectorAll('#know, #again, #reset, #answers button').forEach(button => button.disabled = disabled);
}
function syncFailure(message) {
  syncBlocked = true;
  learningDisabled(true);
  $('sync-status').textContent = message || 'Прогресс не сохранён. Проверьте соединение и обновите страницу.';
}
async function api(path, method = 'GET', body) {
  const response = await fetch(path, {method, headers: {'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken}, body: body === undefined ? undefined : JSON.stringify(body)});
  if (!response.ok) throw Error(response.status === 409 ? 'Прогресс изменён в другой вкладке. Обновите страницу.' : 'Не удалось сохранить прогресс. Проверьте соединение и обновите страницу.');
  return response.json();
}
function save() {
  if (account) {
    if (syncBlocked) return;
    const snapshot = {known: [...state.known], correct: state.correct, total: state.total};
    $('sync-status').textContent = 'Сохраняем прогресс…';
    pendingSaves++;
    syncQueue = syncQueue.then(async () => {
      if (syncBlocked) return;
      const result = await api('/api/progress', 'PUT', {progress: snapshot, version: progressVersion});
      progressVersion = result.version;
      $('sync-status').textContent = 'Прогресс сохранён в аккаунте';
    }).catch(error => syncFailure(error.message)).finally(() => { pendingSaves--; });
  } else {
    try { localStorage.setItem('palabra-v1', JSON.stringify(state)); }
    catch (_) { $('notice').textContent = 'Браузер запрещает сохранение прогресса.'; }
  }
  stats();
}
async function loadAccount() {
  const response = await fetch('/api/account');
  // Public HTTP remains a guest-only vocabulary; passwords are never requested.
  if (response.status === 503) return;
  if (!response.ok) throw Error('Не удалось проверить аккаунт. Обновите страницу.');
  const identity = await response.json();
  if (!identity.user) {
    if (document.getElementById('account-name')) throw Error('Сессия истекла. Войдите снова.');
    return;
  }
  account = identity.user;
  csrfToken = identity.csrf;
  const legacy = {known: state.known.filter(id => words.some(word => word.id === id)), correct: Math.max(0, Math.floor(state.correct)), total: Math.max(0, Math.floor(state.total))};
  legacy.correct = Math.min(legacy.correct, legacy.total);
  const saved = await api('/api/progress');
  state = saved.progress;
  progressVersion = saved.version;
  if (saved.version === 0 && (legacy.known.length || legacy.total)) {
    $('account-tools').hidden = false;
    syncBlocked = true;
    learningDisabled(true);
    async function initialize(value) {
      try {
        $('import-progress').disabled = $('skip-import').disabled = true;
        await api('/api/progress/import', 'POST', value);
        const result = await api('/api/progress');
        state = result.progress;
        progressVersion = result.version;
        syncBlocked = false;
        $('account-tools').hidden = true;
        learningDisabled(false);
        stats();
        filter();
        $('sync-status').textContent = 'Прогресс сохранён в аккаунте';
      } catch (error) { syncFailure(error.message); }
    }
    $('import-progress').onclick = () => initialize(legacy);
    $('skip-import').onclick = () => initialize({known: [], correct: 0, total: 0});
  }
  $('sync-status').textContent = `Аккаунт ${account.username} · прогресс синхронизирован`;
}
function speak(text) {
  if (!window.speechSynthesis) { $('notice').textContent = 'Озвучка недоступна в этом браузере.'; return; }
  const voices = speechSynthesis.getVoices();
  const voice = voices.find(v => v.lang.toLowerCase() === 'es-es') || voices.find(v => v.lang.toLowerCase().startsWith('es'));
  if (!voice) { $('notice').textContent = 'Установи испанский голос в настройках устройства и перезагрузи страницу.'; return; }
  speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = voice.lang;
  utterance.voice = voice;
  utterance.rate = .85;
  utterance.onerror = () => { $('notice').textContent = 'Не удалось воспроизвести звук. Проверь настройки устройства.'; };
  speechSynthesis.speak(utterance);
}
function rebuildStudy(preferredId) {
  const known = new Set(state.known);
  studyPool = pool.filter(word => mode === 'review' ? known.has(word.id) : !known.has(word.id));
  if (mode === 'review') studyPool = shuffle(studyPool);
  index = Math.max(0, studyPool.findIndex(word => word.id === preferredId));
  card();
}
function card() {
  const word = studyPool[index];
  $('study-empty').hidden = Boolean(word);
  $('flashcard').hidden = !word;
  $('next').hidden = !word;
  $('rating').hidden = true;
  if (!word) {
    const topic = $('category').value;
    $('study-empty-title').textContent = mode === 'review' ? 'Пока нечего повторять' : 'Все слова изучены!';
    $('study-empty-text').textContent = mode === 'review'
      ? (topic ? 'В этой теме ещё нет изученных слов. Отметь знакомые слова в карточках или выбери другую тему.' : 'Отметь слова кнопкой «Знаю это слово» в карточках — они появятся здесь.')
      : (topic ? 'В этой теме не осталось неизученных слов. Можно закрепить их в повторении или выбрать другую тему.' : 'Неизученных слов больше нет. Закрепи результат в повторении.');
    $('study-empty-action').textContent = mode === 'review' ? 'Открыть карточки' : 'Перейти к повторению';
    return;
  }
  $('spanish').textContent = word.spanish;
  $('russian').textContent = word.russian;
  $('example').textContent = word.example || '';
  $('example').hidden = !word.example;
  $('word-meta').textContent = word.part_of_speech || '';
  $('word-category').textContent = word.category;
  $('card-number').textContent = `${index + 1} / ${studyPool.length}`;
  $('word-source').hidden = !word.source;
  if (word.source) $('word-source').href = word.source;
  $('translation').hidden = true;
  $('rating').hidden = true;
  $('reveal').hidden = false;
}
function next() {
  if (!studyPool.length) return;
  const previous = studyPool[index].id;
  index++;
  if (index >= studyPool.length) {
    index = 0;
    if (mode === 'review' && studyPool.length > 1) {
      studyPool = shuffle(studyPool);
      if (studyPool[0].id === previous) [studyPool[0], studyPool[1]] = [studyPool[1], studyPool[0]];
    }
  }
  card();
}
function rateWord(known) {
  if (syncBlocked || !studyPool.length) return;
  const word = studyPool[index];
  const nextId = studyPool[(index + 1) % studyPool.length].id;
  state.known = known ? [...new Set([...state.known, word.id])] : state.known.filter(id => id !== word.id);
  save();
  if (mode === 'review' && known) next();
  else rebuildStudy(nextId);
}
function shuffle(items) {
  const result = [...items];
  for (let i = result.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [result[i], result[j]] = [result[j], result[i]];
  }
  return result;
}
function quiz() {
  question = pool[Math.floor(Math.random() * pool.length)];
  answered = false;
  $('quiz-word').textContent = question.spanish;
  $('feedback').textContent = '';
  $('quiz-next').hidden = true;
  $('answers').replaceChildren();
  const distinct = new Map();
  for (const word of shuffle(pool).concat(shuffle(words))) {
    if (word.russian !== question.russian && !distinct.has(word.russian)) distinct.set(word.russian, word);
    if (distinct.size === 3) break;
  }
  for (const word of shuffle([question, ...distinct.values()])) {
    const button = document.createElement('button');
    button.textContent = word.russian;
    button.disabled = syncBlocked;
    button.onclick = () => {
      if (answered) return;
      answered = true;
      state.total++;
      const correct = word.id === question.id;
      if (correct) state.correct++;
      else {
        button.classList.add('wrong');
        state.known = state.known.filter(id => id !== question.id);
      }
      for (const answer of $('answers').children) {
        answer.disabled = true;
        if (answer.textContent === question.russian) answer.classList.add('correct');
      }
      $('feedback').textContent = correct ? '¡Muy bien! Правильно.' : `Правильный ответ: ${question.russian}`;
      $('quiz-next').hidden = false;
      save();
    };
    $('answers').append(button);
  }
}
function dictionary() {
  const query = normalize($('search').value.trim());
  const results = pool.filter(word => normalize(word.spanish + ' ' + word.russian).includes(query));
  const pages = Math.ceil(results.length / PAGE_SIZE);
  page = Math.max(0, Math.min(page, pages - 1));
  const start = page * PAGE_SIZE;
  const known = new Set(state.known);
  $('word-list').replaceChildren();
  for (const word of results.slice(start, start + PAGE_SIZE)) {
    const row = document.createElement('div');
    row.className = 'word-row';
    const spanish = document.createElement('strong');
    spanish.lang = 'es';
    spanish.textContent = word.spanish;
    const detail = document.createElement('div');
    detail.className = 'word-detail';
    const russian = document.createElement('span');
    russian.textContent = word.russian;
    const meta = document.createElement('small');
    meta.textContent = [word.category, word.part_of_speech].filter(Boolean).join(' · ');
    detail.append(russian, meta);
    const status = document.createElement('small');
    status.textContent = known.has(word.id) ? 'Выучено' : '';
    const audio = document.createElement('button');
    audio.className = 'audio';
    audio.textContent = '◖))';
    audio.setAttribute('aria-label', `Произношение: ${word.spanish}`);
    audio.onclick = () => speak(word.spanish);
    row.append(spanish, detail, status, audio);
    $('word-list').append(row);
  }
  $('list-summary').textContent = results.length ? `Показаны ${start + 1}–${Math.min(start + PAGE_SIZE, results.length)} из ${results.length}` : 'Ничего не найдено.';
  $('pagination').hidden = pages <= 1;
  $('page-info').textContent = `Страница ${page + 1} из ${pages || 1}`;
  $('page-prev').disabled = page === 0;
  $('page-next').disabled = page + 1 >= pages;
}
function filter() {
  pool = words.filter(word => !$('category').value || word.category === $('category').value);
  index = page = 0;
  if (mode === 'cards' || mode === 'review') rebuildStudy();
  if (mode === 'quiz') quiz();
  if (mode === 'dictionary') dictionary();
}
function setMode(value) {
  mode = value;
  for (const item of ['cards', 'quiz', 'dictionary']) $(item).hidden = item === 'cards' ? !['cards', 'review'].includes(mode) : item !== mode;
  document.querySelectorAll('[data-mode]').forEach(button => {
    button.classList.toggle('active', button.dataset.mode === mode);
    button.setAttribute('aria-pressed', String(button.dataset.mode === mode));
  });
  $('mode-title').textContent = {cards: 'Изучай новые слова', review: 'Повторяй изученные слова', quiz: 'Проверь, что запомнилось', dictionary: 'Твой большой словарь'}[mode];
  $('mode-description').textContent = {
    cards: 'Здесь только неизученные слова. Знакомые перейдут в повторение.',
    review: 'Изученные слова в случайном порядке. Если забыл слово, нажми «Ещё повторить» — оно вернётся в карточки.',
    quiz: 'Выбери русский перевод. Ошибки помогают понять, что повторить.',
    dictionary: `${words.length} слов и выражений. Выбери тему или найди слово по-испански и по-русски.`
  }[mode];
  if (mode === 'cards' || mode === 'review') rebuildStudy();
  if (mode === 'quiz') quiz();
  if (mode === 'dictionary') dictionary();
}
$('reveal').onclick = () => { $('translation').hidden = false; $('rating').hidden = false; $('reveal').hidden = true; };
$('know').onclick = () => rateWord(true);
$('again').onclick = () => rateWord(false);
$('study-empty-action').onclick = () => setMode(mode === 'review' ? 'cards' : 'review');
$('next').onclick = next;
$('speak').onclick = () => speak(studyPool[index].spanish);
$('quiz-speak').onclick = () => speak(question.spanish);
$('quiz-next').onclick = quiz;
$('category').onchange = filter;
$('search').oninput = () => { page = 0; dictionary(); };
$('page-prev').onclick = () => { page--; dictionary(); };
$('page-next').onclick = () => { page++; dictionary(); };
document.querySelectorAll('[data-mode]').forEach(button => button.onclick = () => setMode(button.dataset.mode));
$('reset').onclick = () => {
  if (confirm('Сбросить весь прогресс в этом браузере?')) { state = {known: [], correct: 0, total: 0}; save(); filter(); }
};
fetch('/api/words').then(response => {
  if (!response.ok) throw Error();
  return response.json();
}).then(async data => {
  words = data;
  const counts = new Map();
  for (const word of words) counts.set(word.category, (counts.get(word.category) || 0) + 1);
  for (const [category, count] of [...counts].sort((a, b) => a[0].localeCompare(b[0], 'ru'))) {
    const option = document.createElement('option');
    option.value = category;
    option.textContent = `${category} · ${count}`;
    $('category').append(option);
  }
  learningDisabled(true);
  await loadAccount();
  initialControls.forEach(control => control.disabled = false);
  filter();
  stats();
  learningDisabled(syncBlocked);
}).catch(() => {
  $('notice').textContent = 'Не удалось загрузить словарь. Обнови страницу.';
  document.querySelectorAll('button,select,input').forEach(button => button.disabled = true);
});
