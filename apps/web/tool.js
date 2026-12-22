const $ = id => document.getElementById(id);
const PERCENT = new Set(['50+ gold', 'loose component']);

const PHRASES = {
  'traits': ['more active traits', 'fewer active traits'],
  'items': ['more finished items', 'fewer finished items'],
  'two-star 4-costs': ['more two-star 4-costs', 'fewer two-star 4-costs'],
  'two-star 5-costs': ['more two-star 5-costs', 'fewer two-star 5-costs'],
  'items on one-stars': ['more items on one-star units', 'fewer items on one-star units'],
  'level': ['a higher level', 'a lower level'],
  'three-star units': ['more three-star units', 'fewer three-star units'],
  '50+ gold': ['50 or more gold unspent more often', '50 or more gold unspent less often'],
  'loose component': ['an unbuilt component more often', 'an unbuilt component less often'],
};

const title = word => word[0].toUpperCase() + word.slice(1);
const groupName = group => group === 'top' ? 'Grandmaster and up' : title(group);
const number = (habit, value) => PERCENT.has(habit) ? `${Math.max(0, value).toFixed(0)}%` : Math.max(0, value).toFixed(1);

function element(tag, text, attributes = {}) {
  const node = document.createElement(tag);
  node.textContent = text;
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  return node;
}

function finding(h, peers) {
  const item = element('li', '');
  const phrase = PHRASES[h.habit][h.verdict === 'higher' ? 0 : 1];
  let direction = '';
  if (h.closer !== null) {
    item.className = h.closer ? 'closer' : 'away';
    const higher = h.closer === (h.verdict === 'higher');
    direction = ` In the study, Master+ games averaged ${higher ? 'higher' : 'lower'} than Gold and Platinum games.`;
  }
  item.append(element('b', `You finish with ${phrase} than is usual for ${peers} players.`),
    `${number(h.habit, h.you)} against ${number(h.habit, h.usual)}, ${Math.min(99, Math.floor(100 * h.sure))}% sure.${direction}`);
  return item;
}

function row(h, peers) {
  const line = element('tr', '', { class: h.verdict ? 'said' : '' });
  line.append(element('th', title(h.words.replace(/^% of games ended with/, 'Games ended with')), { scope: 'row' }),
    element('td', number(h.habit, h.you), { 'data-name': 'You' }),
    element('td', number(h.habit, h.usual), { 'data-name': peers.replace(' and up', '+') }),
    element('td', number(h.habit, h.top), { 'data-name': 'Master+' }),
    element('td', h.verdict ? title(h.verdict) : 'Can’t tell yet'));
  return line;
}

function basis(r, peers, said) {
  if (!r.games) return 'No ranked games this set.';
  const games = `${r.games} ranked ${r.games === 1 ? 'game' : 'games'} this set`;
  if (!r.peers) return `${games}. The study covers Gold and up, so there is nobody of this rank to compare with.`;
  if (!r.enough) return `${games}. It takes at least 20 to say anything about you, so here are the numbers only.`;
  if (said.length) return `Based on ${games}.`;
  return `Based on ${games}. Nothing stands out: with 98% confidence as the bar, none of these averages is clearly different from other ${peers} players.`;
}

function show(r) {
  const peers = r.group ? groupName(r.group) : '';
  const said = r.habits.filter(h => h.verdict).sort((a, b) => (a.closer ?? 1) - (b.closer ?? 1) || b.sure - a.sure);
  $('who').textContent = `${r.name}, ${r.rank}`;
  $('basis').textContent = basis(r, peers, said);
  $('peers').textContent = peers;
  $('findings').replaceChildren(...said.map(h => finding(h, peers)));
  $('habits').replaceChildren(...r.habits.map(h => row(h, peers)));
  $('habits').closest('.scroll').hidden = !r.habits.length;
  $('report').hidden = false;
  $('report').focus();
}

async function* lines(response) {
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let rest = '';
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    const parts = (rest + value).split('\n');
    rest = parts.pop();
    for (const part of parts) yield JSON.parse(part);
  }
}

function say(text, wrong = false) {
  $('status').textContent = text;
  $('status').classList.toggle('is-wrong', wrong);
}

$('ask').addEventListener('submit', async event => {
  event.preventDefault();
  const { name, server } = Object.fromEntries(new FormData(event.target));
  $('go').disabled = true;
  $('report').hidden = true;
  say('Asking Riot for the games.');
  try {
    const response = await fetch('api/player', { method: 'POST', body: JSON.stringify({ name, server }) });
    let ended = false;
    for await (const line of lines(response)) {
      if (line.total) {
        $('progress').hidden = false;
        $('progress').value = line.done / line.total;
        say(`Read ${line.done} of ${line.total} games.`);
      } else {
        ended = true;
        say(line.error ?? '', Boolean(line.error));
        if (line.report) show(line.report);
      }
    }
    if (!ended) throw new Error('no answer');
  } catch {
    say('Something went wrong. Try again.', true);
  } finally {
    $('go').disabled = false;
    $('progress').hidden = true;
  }
});
