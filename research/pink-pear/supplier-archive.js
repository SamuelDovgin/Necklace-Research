/* Imported by scripts/import-pink-pear-research.py. */
(()=>{
 const figures=[...document.querySelectorAll('[data-current-inspo]')];
 const overlay=document.getElementById('current-image-overlay');
 const target=overlay.querySelector('img');
 const open=(i)=>{const source=figures[i];if(!source)return;target.src=source.src;target.alt=source.alt;overlay.setAttribute('aria-hidden','false');document.body.style.overflow='hidden';};
 const close=()=>{overlay.setAttribute('aria-hidden','true');document.body.style.overflow='';target.removeAttribute('src');};
 figures.forEach((img,i)=>{img.addEventListener('click',()=>open(i));img.tabIndex=0;img.setAttribute('role','button');img.setAttribute('aria-label','Enlarge '+img.alt);img.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();open(i);}});});
 document.querySelectorAll('[data-expand-inspo]').forEach(btn=>btn.addEventListener('click',()=>open(Number(btn.getAttribute('data-expand-inspo')))));
 overlay.querySelector('button').addEventListener('click',close);
 overlay.addEventListener('click',e=>{if(e.target===overlay)close();});
 document.addEventListener('keydown',e=>{if(e.key==='Escape')close();});
})();

(function(){const f=document.getElementById('retail-filter');if(!f)return;f.addEventListener('change',()=>{document.querySelectorAll('#retail-comparables .retail-card').forEach(card=>{card.hidden=(f.value!=='all'&&card.dataset.kind!==f.value);});});})();
