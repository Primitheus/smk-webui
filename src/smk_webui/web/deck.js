'use strict';
// Deck tab: navigation cluster mode and the actions behind the nine deck keys.
let deckSaved=null,deckDraft=null,deckBusy=false,keyModePending=null;
const deckTypes=[['none','Nothing'],['open','Open program, shortcut, file or folder'],['url','Open link']];
// the keyboard tints the remapped keys itself; the preview mirrors it
const keyModeTint=(mode,cell)=>mode&&((cell%18>=15&&cell<54)||(mode===1&&cell===102))?[[0,96,255],[255,96,0]][mode-1]:null;
const deckSame=()=>JSON.stringify(deckDraft?.buttons)===JSON.stringify(deckSaved?.buttons);

function renderKeyMode(){
 const c=state.capabilities,o=state.onboard||{},supported=!!c?.key_modes&&state.connected;
 const mode=keyModePending??o.key_mode;
 for(const b of $('key-mode').children){b.disabled=!supported||keyModePending!==null;b.classList.toggle('active',supported&&+b.dataset.mode===mode);}
 $('key-mode-status').textContent=!state.connected?'Connect the keyboard to change modes.':!supported?'Numpad and deck modes need SMK X77 firmware 2.4 or newer. Flash the latest firmware from github.com/Primitheus/smk.':mode===2?'Deck mode is on.':mode===1?'Numpad mode is on.':'Normal keys.';
}

async function setKeyMode(mode){
 keyModePending=mode;renderKeyMode();
 try{const r=await deviceAction('key-mode',{mode});state.onboard={...state.onboard,key_mode:r.key_mode};}
 catch(e){toast(e.message);}
 finally{keyModePending=null;renderKeyMode();}
}

function renderDeck(){
 const box=$('deck-buttons'),dirty=!deckSame();
 $('deck-save').hidden=!dirty;$('deck-discard').hidden=!dirty;$('deck-save').disabled=deckBusy;
 $('deck-status').textContent=deckSaved?.status||'';
 if(box.childElementCount)return;
 deckDraft.buttons.forEach((button,i)=>{
  const card=document.createElement('div');card.className='deck-button';
  const title=document.createElement('div');title.className='deck-button-title';
  const name=document.createElement('strong');name.textContent=deckSaved.keys[i];
  const code=document.createElement('small');code.textContent='F'+(13+i);title.append(name,code);
  const field=(label,element)=>{const l=document.createElement('label');l.className='field';l.append(label,element);return l;};
  const label=document.createElement('input');label.maxLength=40;label.placeholder='Name (optional)';label.value=button.label;
  const type=document.createElement('select');deckTypes.forEach(([v,t])=>type.add(new Option(t,v)));type.value=button.type;
  const target=document.createElement('input');target.maxLength=1024;target.value=button.target;target.spellcheck=false;
  const args=document.createElement('input');args.maxLength=1024;args.value=button.arguments;args.spellcheck=false;args.placeholder='Optional';
  const targetField=field('Target',target),argsField=field('Arguments',args);
  const test=document.createElement('button');test.type='button';test.className='button secondary';test.textContent='Test';
  const show=()=>{const t=type.value;targetField.hidden=t==='none';argsField.hidden=t!=='open';test.disabled=t==='none';target.placeholder=t==='url'?'https://… or steam://…':'C:\\Path\\to\\App.exe';};
  const update=()=>{deckDraft.buttons[i]={label:label.value,type:type.value,target:target.value,arguments:args.value};show();renderDeck();};
  for(const input of [label,target,args])input.oninput=update;type.onchange=update;
  test.onclick=async()=>{
   if(!deckSame()){toast('Save the deck before testing');return;}
   try{await api('deck/test',{index:i});toast('Opened '+(button.label||deckSaved.keys[i]));}catch(e){toast(e.message);}
  };
  card.append(title,field('Name',label),field('Action',type),targetField,argsField,test);box.append(card);show();
 });
}

function adoptDeck(value){
 deckSaved=value;deckDraft={version:1,buttons:structuredClone(value.buttons)};$('deck-buttons').replaceChildren();renderDeck();
}

async function saveDeck(){
 deckBusy=true;renderDeck();
 try{adoptDeck(await api('deck',{version:1,buttons:deckDraft.buttons}));toast('Deck saved');}
 catch(e){toast(e.message);}
 finally{deckBusy=false;renderDeck();}
}

function initDeck(){
 for(const b of $('key-mode').children)b.onclick=()=>setKeyMode(+b.dataset.mode);
 $('deck-save').onclick=saveDeck;
 $('deck-discard').onclick=()=>adoptDeck(deckSaved);
 adoptDeck(state.deck);renderKeyMode();
}
