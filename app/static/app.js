const tg=window.Telegram?.WebApp;tg?.ready();tg?.expand();
const initData=tg?.initData||"",headers={"Content-Type":"application/json","X-Telegram-Init-Data":initData};
const $=id=>document.getElementById(id);
function toast(m){const e=$("toast");e.textContent=m;e.classList.add("show");setTimeout(()=>e.classList.remove("show"),2400)}
async function api(path,method="GET"){const r=await fetch(path,{method,headers});const d=await r.json().catch(()=>({}));if(!r.ok)throw Error(d.detail||"Ошибка");return d}
function render(d){$("points").textContent=d.points;const inv=$("inventory");inv.innerHTML=d.inventory.length?d.inventory.map(x=>`<div class="item"><div class="emoji">${x.emoji}</div><b>${x.name}</b><small>${x.rarity} · Количество: ${x.quantity}</small></div>`).join(""):'<div class="item"><div class="emoji">🧩</div><b>Коллекция пуста</b><small>Получи первый предмет в разделе «Игры».</small></div>'}
async function refresh(){try{render(await api("/api/me"))}catch(e){toast(e.message)}}
document.querySelectorAll(".tab").forEach(b=>b.onclick=()=>{document.querySelectorAll(".tab").forEach(x=>x.classList.toggle("active",x===b));document.querySelectorAll(".panel").forEach(x=>x.classList.toggle("hidden",x.id!==b.dataset.tab))});
$("daily").onclick=async()=>{try{render(await api("/api/daily","POST"));toast("Ежедневный бонус +50 начислен!")}catch(e){toast(e.message)}};
document.querySelectorAll("[data-upgrade]").forEach(b=>b.onclick=async()=>{try{render(await api("/api/upgrade/"+b.dataset.upgrade,"POST"));toast("Предмет добавлен!")}catch(e){toast(e.message)}});
document.querySelectorAll("[data-task]").forEach(b=>b.onclick=async()=>{try{render(await api("/api/task/"+b.dataset.task,"POST"));b.textContent="Готово";b.disabled=true;toast("Награда начислена!")}catch(e){toast(e.message)}});
if(!initData)toast("Открой приложение через Telegram после настройки бота и HTTPS.");else refresh();
