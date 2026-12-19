"use strict";
const $ = id => document.getElementById(id);
const esc = value => String(value ?? "").replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;").replaceAll("'","&#39;");
const state = {materials:[], orders:[], selected:null, current:null, editId:null, deleteId:null, busy:false, generation:0, detailGeneration:0};
const csrf = document.querySelector("[name=csrfmiddlewaretoken]").value;
const badge = order => '<span class="status-pill st-'+esc(order.status)+'">'+esc(order.status_label)+'</span>';
const date = value => new Date(value).toLocaleString("ru-RU", {dateStyle:"short", timeStyle:"short"});
function errorText(data) {
  if(typeof data === "string") return data;
  if(data?.detail) return String(data.detail);
  return Object.entries(data || {}).map(([key,val])=>key+": "+(Array.isArray(val)?val.join("; "):String(val))).join(" · ");
}
async function request(url, opts={}) {
  let res;
  try { res = await fetch(url, {credentials:"same-origin", ...opts, headers:{"Accept":"application/json","Content-Type":"application/json","X-CSRFToken":csrf,...(opts.headers||{})}}); }
  catch { throw new Error("API временно недоступен. Проверьте подключение и нажмите «Обновить»."); }
  let data=null;
  if(res.status !== 204) { try { data=await res.json(); } catch { /* HTML errors are handled by status below */ } }
  if(!res.ok){
    if(res.status===401 || res.status===403) throw new Error("Доступ запрещён или сеанс закончился. Выполните вход повторно.");
    if(res.status===404) throw new Error("Заявка не найдена или недоступна этому пользователю.");
    if(res.status>=500) throw new Error("API временно недоступен. Операция не подтверждена; обновите данные перед повтором.");
    throw new Error("Ошибка "+res.status+": "+(errorText(data)||"Проверьте введённые данные."));
  }
  return data;
}
function notify(text,ok=true) {
  $("alert").className="alert my-3 "+(ok?"alert-success":"alert-danger");
  $("alert").textContent=text;
}
function formError(text=""){
  $("form-error").classList.toggle("d-none",!text);
  $("form-error").textContent=text;
}
function renderInventory(){
  $("inventory").innerHTML=state.materials.map(m=>'<article class="card inventory-item"><div class="card-body"><div class="text-secondary small mb-1">'+esc(m.category_label)+' · '+esc(m.sku)+'</div><div class="inventory-name">'+esc(m.name)+'</div><div class="inventory-count">'+m.available+' <span class="inventory-unit">ед.</span></div></div></article>').join("");
}
function renderOrders(){
  $("order-count").textContent="Записей: "+state.orders.length;
  $("empty").classList.toggle("d-none",state.orders.length!==0);
  $("orders").innerHTML=state.orders.map(o=>'<tr class="'+(o.id===state.selected?"selected-row":"")+'"><td><div class="fw-semibold">№'+o.id+' · '+esc(o.material_name)+'</div><div class="text-secondary small">'+esc(o.category_label)+'</div></td><td>'+o.quantity+'</td><td>'+badge(o)+'</td><td class="text-end"><button class="btn btn-sm btn-outline-primary" type="button" data-open="'+o.id+'">Открыть</button></td></tr>').join("");
}
function renderDetail(o,events){
  if(!o){$("detail").innerHTML='<div class="card-body text-secondary">Выберите заявку в журнале, чтобы просмотреть её данные и историю.</div>';return;}
  let actions=[];
  if(o.status==="draft") actions=[["reserve","Зарезервировать","primary"],["edit","Редактировать","outline-secondary"],["cancel","Отменить заявку","outline-secondary"],["delete","Удалить","outline-danger"]];
  if(o.status==="reserved") actions=[["issue","Выдать","primary"],["cancel","Снять резерв","outline-secondary"]];
  if(o.status==="cancelled") actions=[["delete","Удалить","outline-danger"]];
  $("detail").innerHTML='<div class="card-body"><div class="detail-header"><h2>Заявка №'+o.id+'</h2>'+badge(o)+'</div>'+
    '<dl class="detail-grid"><div><dt>Материал</dt><dd>'+esc(o.material_name)+'</dd></div><div><dt>Количество</dt><dd>'+o.quantity+' ед.</dd></div><div><dt>Свободный остаток</dt><dd>'+o.available+' ед.</dd></div><div><dt>Создано</dt><dd>'+esc(date(o.created_at))+'</dd></div></dl>'+
    '<div class="text-secondary small">Назначение</div><div class="fw-semibold">'+esc(o.purpose)+'</div>'+
    '<div class="actions">'+actions.map(a=>'<button class="btn btn-sm btn-'+a[2]+'" data-action="'+a[0]+'" type="button">'+a[1]+'</button>').join("")+'</div>'+
    '<h3 class="history-title">История событий</h3>'+
    (events.length?events.map(e=>'<article class="event"><b>'+esc(e.kind_label)+'</b><p>'+esc(e.details)+'</p><time>'+esc(date(e.created_at))+' · '+esc(e.actor)+'</time></article>').join(""):'<p class="text-secondary">Событий пока нет.</p>')+'</div>';
}
async function select(id){
  const revision=++state.detailGeneration;
  state.selected=id; state.current=null;renderOrders();
  if(id===null){renderDetail(null,[]);return;}
  try {
    const [order,history]=await Promise.all([request('/api/orders/'+id+'/'),request('/api/orders/'+id+'/history/')]);
    if(revision!==state.detailGeneration)return;
    state.current=order;renderDetail(order,history);
  } catch(e){if(revision===state.detailGeneration){state.selected=null;renderDetail(null,[]);renderOrders();notify(e.message,false);}}
}
async function load(preferred=state.selected){
  const revision=++state.generation;
  const query=new URLSearchParams();
  if($("status-filter").value)query.set("status",$("status-filter").value);
  if($("category-filter").value)query.set("category",$("category-filter").value);
  const [materials,orders]=await Promise.all([request("/api/materials/"),request("/api/orders/"+(query.size?"?"+query:""))]);
  if(revision!==state.generation)return;
  state.materials=materials;state.orders=orders;
  renderInventory();renderOrders();
  await select(orders.some(o=>o.id===preferred)?preferred:(orders[0]?.id??null));
}
function safeLoad(){load().catch(e=>notify(e.message,false));}
function openForm(order=null){
  state.editId=order?.id??null;
  $("dialog-title").textContent=order?"Редактирование заявки №"+order.id:"Новая заявка";
  $("material").innerHTML=state.materials.map(m=>'<option value="'+m.id+'">'+esc(m.name)+' — остаток '+m.available+' ед.</option>').join("");
  if(order)$("material").value=order.material;
  $("quantity").value=order?.quantity??1;$("purpose").value=order?.purpose??"";
  formError();$("order-dialog").showModal();
}
async function mutate(fn,success,preferred){
  if(state.busy)return;
  state.busy=true;
  try{const result=await fn();notify(success);try{await load(preferred===undefined?result?.id:preferred);}catch(e){notify(success+" Но не удалось обновить страницу: "+e.message,false);}}
  catch(e){notify(e.message,false);}
  finally{state.busy=false;}
}
$("new").addEventListener("click",()=>openForm());
$("close-dialog").addEventListener("click",()=>$("order-dialog").close());
$("cancel-form").addEventListener("click",()=>$("order-dialog").close());
$("order-form").addEventListener("submit",async e=>{
  e.preventDefault();if(state.busy)return;
  state.busy=true;$("save-form").disabled=true;
  const editing=state.editId;
  try{
    formError();
    const order=await request(editing?"/api/orders/"+editing+"/":"/api/orders/",{method:editing?"PATCH":"POST",body:JSON.stringify({material:Number($("material").value),quantity:Number($("quantity").value),purpose:$("purpose").value})});
    $("order-dialog").close();notify(editing?"Данные заявки обновлены.":"Заявка создана.");
    try{await load(order.id);}catch(e){notify("Заявка сохранена, но список не обновился: "+e.message,false);}
  }catch(e){formError(e.message);}
  finally{state.busy=false;$("save-form").disabled=false;}
});
$("orders").addEventListener("click",e=>{const btn=e.target.closest("[data-open]");if(btn)select(Number(btn.dataset.open));});
$("detail").addEventListener("click",e=>{
  const btn=e.target.closest("[data-action]");if(!btn||!state.current||state.busy)return;
  const a=btn.dataset.action,o=state.current;
  if(a==="edit"){openForm(o);return;}
  if(a==="delete"){state.deleteId=o.id;$("delete-text").textContent="Заявка №"+o.id+" («"+o.material_name+"») будет удалена из журнала.";$("delete-dialog").showModal();return;}
  if(a==="cancel"&&!confirm("Подтвердить отмену заявки №"+o.id+"?"))return;
  const label={reserve:"Материал зарезервирован.",issue:"Выдача завершена.",cancel:"Заявка отменена."}[a];
  mutate(()=>request("/api/orders/"+o.id+"/transition/",{method:"POST",body:JSON.stringify({action:a})}),label,o.id);
});
$("cancel-delete").addEventListener("click",()=>$("delete-dialog").close());
$("confirm-delete").addEventListener("click",()=>{
  const id=state.deleteId;$("delete-dialog").close();
  mutate(()=>request("/api/orders/"+id+"/",{method:"DELETE"}),"Заявка удалена.",null);
});
$("status-filter").addEventListener("change",safeLoad);
$("category-filter").addEventListener("change",safeLoad);
$("reset-filters").addEventListener("click",()=>{$("status-filter").value="";$("category-filter").value="";safeLoad();});
$("refresh").addEventListener("click",safeLoad);
safeLoad();
