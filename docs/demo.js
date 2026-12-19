const slots = [...document.querySelectorAll('#roster li')];
const button = document.querySelector('#pick');
const result = document.querySelector('#name');
const count = document.querySelector('#count');
let remaining = [...slots];
let previous;
let round = 1;

button.addEventListener('click', () => {
  if (!remaining.length) {
    round++;
    remaining = [...slots];
    slots.forEach(slot => slot.classList.remove('drawn'));
  }
  const options = remaining.length === slots.length
    ? remaining.filter(slot => slot !== previous) : remaining;
  const selected = options[Math.floor(Math.random() * options.length)];
  previous = selected;
  remaining.splice(remaining.indexOf(selected), 1);
  selected.classList.add('drawn');
  result.textContent = selected.textContent;
  count.textContent = `第 ${round} 轮 · ${slots.length - remaining.length} / ${slots.length}`;
});
button.disabled = false;
