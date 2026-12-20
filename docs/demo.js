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

// 仅在用户点击后读取浏览器提供的系统信息，不上传或保存检测结果。
async function detectWindows() {
  const hints = navigator.userAgentData;
  const ua = navigator.userAgent;
  if (hints?.platform ? hints.platform !== 'Windows' : !/Windows NT/i.test(ua)) {
    return { message: '未检测到 Windows。此程序仅支持 Windows 10 / 11，可为其他电脑手动下载。' };
  }
  if (/Windows NT [1-6]\./i.test(ua) || /Windows Phone/i.test(ua)) {
    return { message: '当前系统不在支持范围内。请在 Windows 10 / 11 电脑上运行。' };
  }
  const unknown = { message: '浏览器无法确认系统位数，请按目标电脑的系统类型手动选择。' };
  if (/ARM|aarch64/i.test(ua)) return unknown;
  if (hints?.getHighEntropyValues) {
    try {
      const info = await hints.getHighEntropyValues(['architecture', 'bitness', 'wow64']);
      if (info.architecture !== 'x86') return unknown;
      // WOW64 表示在 64 位 Windows 中运行 32 位浏览器。
      if (info.wow64 || info.bitness === '64') return { arch: 'x64' };
      if (info.bitness === '32') {
        if (info.wow64 === false) return { arch: 'x86' };
        return unknown;
      }
    } catch {
      // Chromium 的精简 UA 可能固定显示 Win64，不据此推断位数。
    }
    return unknown;
  }
  if (/Win64|WOW64|x64|AMD64/i.test(ua)) return { arch: 'x64' };
  return unknown;
}

const check = document.querySelector('#check-system');
const statusLine = document.querySelector('#system-result');
const packages = document.querySelectorAll('.package');
check.querySelector('span').textContent = '下载 ZIP';
check.addEventListener('click', async () => {
  if (check.hasAttribute('aria-busy')) return;
  check.setAttribute('aria-busy', 'true');
  packages.forEach(row => row.classList.remove('recommended'));
  statusLine.textContent = '正在检测这台设备的系统类型…';
  const { arch, message } = await detectWindows();
  check.removeAttribute('aria-busy');
  if (!arch) {
    statusLine.textContent = message;
    return;
  }
  const bits = arch === 'x64' ? 64 : 32;
  const row = document.querySelector(`.package[data-arch="${arch}"]`);
  row.classList.add('recommended');
  statusLine.textContent = `检测到 ${bits} 位 Windows，已请求下载 ${arch} 版 ZIP。若下载未开始，请点击下方高亮按钮。`;
  row.querySelector('a[download][href$=".zip"]').click();
});
