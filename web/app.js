const $ = (id) => document.getElementById(id);
let show = null, seat = null, booking = null, timer = null;

async function api(path, body) {
  const res = await fetch('/api' + path, body === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : res.statusText);
  return data;
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
}

const say = (text) => { $('status').textContent = text; };

async function showEvents() {
  show = booking = null;
  clearTimeout(timer);
  $('events').hidden = false;
  $('hall').hidden = $('checkout').hidden = true;
  const events = await api('/events');
  $('events').replaceChildren(...events.map((e) => {
    const card = el('button', 'card');
    card.append(el('h3', '', e.name),
      el('p', '', `${e.venue} · ${new Date(e.starts_at).toDateString()}`),
      el('p', '', `₹${e.price} · ${e.free_seats} of ${e.total_seats} seats free`));
    card.onclick = () => showHall(e);
    return card;
  }));
}

async function showHall(e) {
  show = e; seat = null; booking = null;
  $('events').hidden = true;
  $('hall').hidden = false;
  $('checkout').hidden = true;
  $('title').textContent = e.name;
  await drawSeats();
}

async function drawSeats() {
  if (!show) return;
  const seats = await api(`/events/${show.id}/seats`);
  const rows = {};
  for (const s of seats) (rows[s.label[0]] ||= []).push(s);
  $('seats').replaceChildren(...Object.values(rows).map((list) => {
    const row = el('div', 'row');
    row.append(...list.map((s) => {
      const b = el('button', `seat ${s.status}${s.label === seat ? ' picked' : ''}`, s.label);
      b.disabled = s.status !== 'free';
      b.onclick = () => pick(s.label);
      return b;
    }));
    return row;
  }));
}

function pick(label) {
  clearTimeout(timer);
  seat = label; booking = null;
  $('checkout').hidden = false;
  $('hold').hidden = false;
  $('pay').hidden = true;
  say('');
  $('seatname').textContent = `Seat ${label} · ₹${show.price}`;
  drawSeats();
}

$('hold').onsubmit = async (e) => {
  e.preventDefault();
  try {
    booking = await api('/bookings', { event_id: show.id, seat, customer: new FormData(e.target).get('customer') });
    $('hold').hidden = true;
    $('pay').hidden = false;
    say('Seat held for 5 minutes. Pay to keep it.');
  } catch (err) { say(err.message); }
  drawSeats();
};

$('pay').onclick = async () => {
  try {
    await api(`/bookings/${booking.id}/pay`, {});
    $('pay').hidden = true;
    say('Processing payment…');
    poll(booking.id);
  } catch (err) { say(err.message); }
};

async function poll(id) {
  if (!booking || booking.id !== id) return;
  const b = await api(`/bookings/${id}`).catch(() => null);
  if (b && b.status === 'failed') say('Payment failed. The seat is free again.');
  else if (b && b.ticket_code) say(`Booked! Your ticket code is ${b.ticket_code}.`);
  else {
    if (b && b.status === 'confirmed') say('Payment received, preparing your ticket…');
    timer = setTimeout(() => poll(id), 1000);
    return;
  }
  drawSeats();
}

document.querySelector('header a').onclick = (e) => { e.preventDefault(); showEvents(); };
setInterval(() => drawSeats().catch(() => {}), 5000);
showEvents().catch((e) => { $('events').textContent = e.message; });
