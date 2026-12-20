/* Interactive layout geometry for the barcode printer. Display only; never used for PDF generation. */
(function (global) {
    'use strict';
    const meta = {
        cols: ['Spalten','Anzahl der Etiketten nebeneinander.','Spalten'],
        rows: ['Zeilen','Anzahl der Etiketten untereinander.','Zeilen'],
        left: ['Linker Rand','Von der linken A4-Kante bis zum ersten Etikett.','Rand links'],
        top: ['Oberer Rand','Von der oberen A4-Kante bis zum ersten Etikett.','Rand oben'],
        pitch_x: ['Raster horizontal','Von Etikettenanfang zu Etikettenanfang, nicht nur der Zwischenraum.','Raster X'],
        pitch_y: ['Standardraster vertikal','Von Zeilenanfang zu Zeilenanfang. Gilt nur für Zwischenräume ohne individuellen Wert.','Standardraster Y'],
        label_w: ['Etikettenbreite','Gesamte Breite eines Etiketts, einschließlich Laminierung.','Breite Etikett'],
        label_h: ['Etikettenhöhe','Gesamte Höhe eines Etiketts, einschließlich Laminierung.','Höhe Etikett'],
        field_x: ['Abstand Druckfeld von links','Vom linken Etikettenrand zur Sollposition des Druckfelds.','Feld X'],
        field_y: ['Abstand Druckfeld von oben','Vom oberen Etikettenrand zur Sollposition des Druckfelds.','Feld Y'],
        field_w: ['Druckfeldbreite','Breite des bedruckbaren Bereichs.','Breite Feld'],
        field_h: ['Druckfeldhöhe','Höhe des bedruckbaren Bereichs.','Höhe Feld'],
        inset: ['Innenabstand','Mindestabstand zwischen Druckfeldrand und Barcodebereich einschließlich Ruhezonen.','Innenabstand'],
        bar_h: ['Balkenhöhe','Höhe der schwarzen Barcodebalken.','Balkenhöhe'],
        font_h: ['Zifferngröße','Schriftgröße der lesbaren Ziffern (Schriftkörper, nicht die tatsächliche Glyphenhöhe).','Zifferngröße'],
        offset_x: ['Horizontale Feinjustierung','Verschiebung von der Soll- zur Istposition; positiv nach rechts.','Korrektur X'],
        offset_y: ['Vertikale Feinjustierung','Verschiebung von der Soll- zur Istposition; positiv nach unten.','Korrektur Y'],
    };
    const sheetKeys = ['cols','rows','left','top','pitch_x','pitch_y','label_w','label_h'];
    const detailKeys = ['field_x','field_y','field_w','field_h','inset','bar_h','font_h','offset_x','offset_y'];
    const rowGapKey = i => 'row_gap_'+i;
    const rowGapIndex = key => /^row_gap_(?:[0-9]|[1-4][0-9])$/.test(key||'') ? Number(key.slice(8)) : -1;
    const isRowGap = key => rowGapIndex(key)>=0;
    const override = (d,i) => d.row_gaps?.[i] ?? null;
    const effectiveGap = (d,i) => override(d,i) ?? (d.pitch_y-d.label_h);
    function rowPositions(d) {
        const ys=[d.top];
        for(let i=0;i<d.rows-1;i++)ys.push(ys[i]+(override(d,i)===null?d.pitch_y:d.label_h+override(d,i)));
        return ys;
    }
    function metaFor(key) {
        if(!isRowGap(key))return meta[key];
        const i=rowGapIndex(key),range=(i+1)+'–'+(i+2);
        return ['Abstand Zeile '+range,'Freier Abstand zwischen Unterkante der oberen und Oberkante der folgenden Etikettenzeile.','Z '+range];
    }
    const valueFor = (d,key) => isRowGap(key)?effectiveGap(d,rowGapIndex(key)):d[key];
    const number = n => Number(n.toFixed(5));
    const point = n => number(n);
    const fmt = (key,n) => n.toLocaleString('de-DE',{maximumFractionDigits:2}) + (key==='cols'||key==='rows'?'':' mm');
    const rect = (x,y,w,h,cls='') => '<rect class="'+cls+'" x="'+point(x)+'" y="'+point(y)+'" width="'+point(Math.max(0,w))+'" height="'+point(Math.max(0,h))+'"/>';
    const line = (x1,y1,x2,y2,cls='') => '<line class="'+cls+'" x1="'+point(x1)+'" y1="'+point(y1)+'" x2="'+point(x2)+'" y2="'+point(y2)+'"/>';
    const group = (key,content,cls='') => '<g class="dim-target '+cls+'" data-dim="'+key+'">'+content+'</g>';
    const hitRect = (key,x,y,w,h,cls='') => group(key,rect(x,y,w,h,'dim-area '+cls));
    // Thin visible line + generous transparent hit stroke. Ticks remain reachable at zero.
    function dimension(key,x1,y1,x2,y2,axis) {
        const tick=axis==='x'?[0,2.4]:[2.4,0];
        const [tx,ty]=tick;
        return group(key, line(x1,y1,x2,y2,'dim-line')+
            line(x1-tx,y1-ty,x1+tx,y1+ty,'dim-line')+
            line(x2-tx,y2-ty,x2+tx,y2+ty,'dim-line')+
            line(x1,y1,x2,y2,'dim-hit')+
            rect(x1-1.6,y1-1.6,3.2,3.2,'dim-endpoint')+
            rect(x2-1.6,y2-1.6,3.2,3.2,'dim-endpoint'), 'measure');
    }
    function guide(key,x1,y1,x2,y2) {
        return group(key,line(x1,y1,x2,y2,'dim-guide'));
    }
    function edge(key,x1,y1,x2,y2) {
        return group(key,line(x1,y1,x2,y2,'dim-edge')+line(x1,y1,x2,y2,'dim-edge-hit'));
    }
    function sheetSvg(d) {
        let back=rect(0,0,210,297,'paper'), labels='', fields='', edges='', spaces='', nominal='';
        const right=d.left+(d.cols-1)*d.pitch_x+d.label_w;
        const ys=rowPositions(d),bottom=ys[ys.length-1]+d.label_h;
        let rowMeasures='',defaultGuides='';
        for(let i=0;i<ys.length-1;i++){
            const start=ys[i]+d.label_h,end=ys[i+1],key=rowGapKey(i);
            if(end>start)spaces+=hitRect(key,d.left,start,right-d.left,end-start,'gap-area');
            rowMeasures+=dimension(key,212,start,212,end,'y');
            // Show which gaps still follow the standard; do not steal their hit targets.
            if(override(d,i)===null&&end>start)defaultGuides+=group('pitch_y',rect(d.left,start,right-d.left,end-start,'default-gap-guide'));
        }
        back+=hitRect('left',0,d.top,d.left,Math.max(0,Math.min(bottom,297)-d.top),'margin-area');
        back+=hitRect('top',0,0,210,d.top,'margin-area');
        for(let r=0;r<d.rows;r++) for(let c=0;c<d.cols;c++){
            const x=d.left+c*d.pitch_x,y=ys[r];
            const fx=x+d.field_x+d.offset_x,fy=y+d.field_y+d.offset_y;
            labels+=hitRect('label_h',x,y,d.label_w,d.label_h,'label-area');
            // Show both geometrical edges; the detail diagram disambiguates overlapping ones.
            edges+=edge('label_w',x,y+d.label_h,x+d.label_w,y+d.label_h)+edge('label_h',x,y,x,y+d.label_h);
            if(c<d.cols-1&&d.pitch_x>d.label_w) spaces+=hitRect('pitch_x',x+d.label_w,y,d.pitch_x-d.label_w,d.label_h,'gap-area');
            fields+=hitRect('field_w',fx,fy,d.field_w,d.field_h,'field-area');
            if(d.offset_x||d.offset_y) nominal+=rect(x+d.field_x,y+d.field_y,d.field_w,d.field_h,'nominal-area');
            edges+=edge('field_w',fx,fy,fx+d.field_w,fy)+edge('field_w',fx,fy+d.field_h,fx+d.field_w,fy+d.field_h)+edge('field_h',fx+d.field_w,fy,fx+d.field_w,fy+d.field_h);
        }
        const colBracket=dimension('cols',d.left,-10,right,-10,'x');
        const rowBracket=dimension('rows',-10,d.top,-10,bottom,'y');
        const marginX=dimension('left',0,-2,d.left,-2,'x');
        const marginY=dimension('top',-2,0,-2,d.top,'y');
        // If a second column/row does not exist, the pitch remains a setting but is not applied.
        const px=d.cols>1?dimension('pitch_x',d.left,-2,d.left+d.pitch_x,-2,'x'):'';
        const firstStandard=ys.findIndex((_,i)=>i<d.rows-1&&override(d,i)===null);
        const py=firstStandard>=0?dimension('pitch_y',-2,ys[firstStandard],-2,ys[firstStandard+1],'y'):'';
        return back+'<g class="sheet-contents">'+labels+spaces+defaultGuides+nominal+fields+edges+'</g>'+colBracket+rowBracket+marginX+marginY+px+py+rowMeasures;
    }
    function detailSvg(d) {
        // First label in local coordinates; cropped below the print zone to magnify it.
        const nx=d.field_x,ny=d.field_y,fx=nx+d.offset_x,fy=ny+d.offset_y;
        const x0=Math.min(0,nx,fx), x1=Math.max(d.label_w,nx+d.field_w,fx+d.field_w);
        const y0=Math.min(0,ny,fy), y1=Math.max(Math.min(d.label_h, Math.max(ny,fy)+d.field_h+3),ny+d.field_h,fy+d.field_h);
        const s=Math.min(207/Math.max(1,x1-x0),108/Math.max(1,y1-y0));
        const X=x=>59+(207-(x1-x0)*s)/2+(x-x0)*s;
        const Y=y=>44+(y-y0)*s;
        const W=w=>w*s;
        const lx=X(0),ly=Y(0), ax=X(fx),ay=Y(fy), nw=X(nx),nh=Y(ny), w=W(d.field_w),h=W(d.field_h);
        const crop=Math.max(0,Math.min(d.label_h,y1));
        let out=rect(lx,ly,W(d.label_w),W(crop),'label-area');
        if(crop<d.label_h) out+=line(lx,Y(crop),X(d.label_w),Y(crop),'crop-edge');
        out+=rect(nw,nh,w,h,'nominal-area');
        out+=hitRect('field_w',ax,ay,w,h,'field-area');
        // Insets are minimum distances, not an instruction to stretch the barcode to the border.
        const insetX=Math.min(d.inset,d.field_w/2),insetY=Math.min(d.inset,d.field_h/2);
        const ix=W(insetX),iy=W(insetY);
        out+=rect(ax+ix,ay+iy,Math.max(0,w-2*ix),Math.max(0,h-2*iy),'inner-area');
        out+=group('inset',
            rect(ax,ay,ix,h,'dim-area inset-area')+
            rect(ax+w-ix,ay,ix,h,'dim-area inset-area')+
            rect(ax+ix,ay,Math.max(0,w-2*ix),iy,'dim-area inset-area')+
            rect(ax+ix,ay+h-iy,Math.max(0,w-2*ix),iy,'dim-area inset-area'));
        const contentH=d.bar_h+d.font_h+0.8;
        const barTop=fy+(d.field_h-contentH)/2, barBottom=barTop+d.bar_h;
        const fontTop=barBottom+0.8;
        const module=Math.max(0,Math.min(.28,(d.field_w-2*d.inset)/88));
        const barLeft=fx+(d.field_w-68*module)/2;
        let bars='';
        // Representative barcode drawing (not intended for scanning), to actual bar-height scale.
        const runs=[2,1,1,2,3,2,1,1,2,2,3,1,1,3,1,1,2,3,2,1,1,3,2,1,1,1,2,3,3,1,2,3,3,1,1,1,2];
        let k=0;
        for(let i=0;i<runs.length&&k<68;i++){
            const n=Math.min(runs[i],68-k);
            if(i%2===0&&module>0)bars+=rect(X(barLeft+k*module),Y(barTop),W(n*module),W(d.bar_h),'barcode-bar');
            k+=n;
        }
        out+=group('bar_h',bars+rect(X(barLeft),Y(barTop),W(68*module),W(d.bar_h),'barcode-hit'));
        out+=group('font_h',rect(X(fx),Y(fontTop),w,W(d.font_h),'font-zone')+
            '<text class="sample-digits" x="'+point(X(fx+d.field_w/2))+'" y="'+point(Y(fontTop+.75*d.font_h))+'" font-size="'+point(W(d.font_h))+'" text-anchor="middle">123456</text>');
        out+=edge('field_w',ax,ay+h,ax+w,ay+h)+edge('field_h',ax+w,ay,ax+w,ay+h);
        // Dedicated lanes make identical, negative and zero distances independently selectable.
        out+=guide('field_x',lx,12,lx,ly)+guide('field_x',nw,12,nw,nh)+
             guide('offset_x',nw,26,nw,nh)+guide('offset_x',ax,26,ax,ay)+
             guide('field_y',13,ly,lx,ly)+guide('field_y',13,nh,nw,nh)+
             guide('offset_y',31,nh,nw,nh)+guide('offset_y',31,ay,ax,ay)+
             guide('field_w',ax,ay+h,ax,171)+guide('field_w',ax+w,ay+h,ax+w,171)+
             guide('field_h',ax+w,ay,279,ay)+guide('field_h',ax+w,ay+h,279,ay+h)+
             guide('inset',ax,ay+h,ax,186)+guide('inset',ax+ix,ay+h,ax+ix,186)+
             guide('bar_h',X(barLeft+68*module),Y(barTop),297,Y(barTop))+
             guide('bar_h',X(barLeft+68*module),Y(barBottom),297,Y(barBottom))+
             guide('font_h',ax+w,Y(fontTop),315,Y(fontTop))+
             guide('font_h',ax+w,Y(fontTop+d.font_h),315,Y(fontTop+d.font_h));
        out+=dimension('field_x',lx,12,nw,12,'x')+
             dimension('offset_x',nw,26,ax,26,'x')+
             dimension('field_y',13,ly,13,nh,'y')+
             dimension('offset_y',31,nh,31,ay,'y')+
             dimension('field_w',ax,171,ax+w,171,'x')+
             dimension('field_h',279,ay,279,ay+h,'y')+
             dimension('inset',ax,186,X(fx+insetX),186,'x')+
             dimension('bar_h',297,Y(barTop),297,Y(barBottom),'y')+
             dimension('font_h',315,Y(fontTop),315,Y(fontTop+d.font_h),'y');
        return out;
    }
    function chipMarkup(keys) {
        return keys.map(k=>'<button type="button" class="dim-chip" data-dim="'+k+'" title="'+metaFor(k)[0]+'" aria-pressed="false"><span>'+metaFor(k)[2]+'</span><b data-dim-value="'+k+'">–</b></button>').join('');
    }
    function mount(root) {
        const sheet=root.querySelector('#sheet'), detail=root.querySelector('#sheet-detail');
        const hint=root.querySelector('#dim-hint'), clear=root.querySelector('#dim-clear');
        const aside=root.querySelector('.columns>aside');
        root.querySelector('#sheet-dimensions').innerHTML=chipMarkup(sheetKeys);
        root.querySelector('#detail-dimensions').innerHTML=chipMarkup(detailKeys);
        const gapChips=root.querySelector('#row-gap-dimensions');
        let renderedGapCount=-1;
        let hover=null,focused=null,pinned=null,layout=null;
        const keyOf=el=>el&&el.closest?el.closest('[data-dim]')?.dataset.dim||null:null;
        function apply() {
            const active=hover||focused||pinned;
            root.querySelectorAll('[data-dim]').forEach(el=>{
                const on=!!active&&el.dataset.dim===active;
                el.classList.toggle('dim-active',on);
                if(el.classList.contains('dim-chip'))el.setAttribute('aria-pressed',String(on));
            });
            const info=metaFor(active);
            if(active&&info){
                const value=layout?fmt(active,valueFor(layout,active)):'–';
                const inherited=layout&&isRowGap(active)&&override(layout,rowGapIndex(active))===null?' (Standard)':'';
                hint.textContent=info[0]+' · '+value+inherited+' — '+info[1];
            }else hint.textContent='Mit der Maus über ein Feld, eine Kante, eine Fläche oder eine Maßlinie fahren. Antippen fixiert die Auswahl.';
            clear.hidden=!pinned;
        }
        function bringDiagramIntoView(key) {
            if(!key||!aside||global.innerWidth<=850)return;
            const target=(sheetKeys.includes(key)||isRowGap(key))?sheet:detail;
            const r=target.getBoundingClientRect(),box=aside.getBoundingClientRect();
            const top=box.top+Math.min(90,hint.parentElement.getBoundingClientRect().height+4);
            if(r.bottom>box.bottom-8)aside.scrollTop+=r.bottom-box.bottom+8;
            else if(r.top<top)aside.scrollTop+=r.top-top;
        }
        function render(d) {
            layout=d;
            if(d){
                const count=Math.max(0,d.rows-1);
                if(gapChips&&renderedGapCount!==count){
                    renderedGapCount=count;
                    gapChips.innerHTML=chipMarkup(Array.from({length:count},(_,i)=>rowGapKey(i)));
                    gapChips.hidden=count===0;
                }
                const exists=key=>!isRowGap(key)||rowGapIndex(key)<count;
                if(!exists(hover))hover=null;
                if(!exists(focused))focused=null;
                if(!exists(pinned))pinned=null;
            }
            const valid=d&&Number.isInteger(d.cols)&&Number.isInteger(d.rows)&&d.rows*d.cols<=200;
            sheet.innerHTML=valid?sheetSvg(d):'';
            detail.innerHTML=valid?detailSvg(d):'';
            root.querySelectorAll('[data-dim-value]').forEach(el=>{
                el.textContent=d?fmt(el.dataset.dimValue,valueFor(d,el.dataset.dimValue)):'–';
            });
            // Keep selection when the geometry is rebuilt after typing a value.
            apply();
        }
        root.addEventListener('pointerover',e=>{
            if(e.pointerType==='touch')return;
            const k=keyOf(e.target);
            if(k&&k!==hover){hover=k;apply();if(e.target.closest('.dim-field'))bringDiagramIntoView(k);}
        });
        root.addEventListener('pointerout',e=>{
            if(e.pointerType==='touch')return;
            const k=keyOf(e.target);
            if(k&&k===hover&&keyOf(e.relatedTarget)!==k){hover=null;apply();}
        });
        root.addEventListener('focusin',e=>{focused=keyOf(e.target);apply();if(e.target.closest('.dim-field'))bringDiagramIntoView(focused);});
        root.addEventListener('focusout',e=>{focused=keyOf(e.relatedTarget);apply();});
        root.addEventListener('click',e=>{
            if(e.target.closest('#dim-clear')){pinned=null;hover=null;focused=null;apply();return;}
            const k=keyOf(e.target);
            if(!k)return;
            pinned=k;apply();
            if(e.target.closest('.preview')){
                const field=root.querySelector('#f_'+k);if(!field)return;const bounds=field.getBoundingClientRect();
                if(bounds.top<0||bounds.bottom>global.innerHeight)field.scrollIntoView({block:'center',behavior:'smooth'});
            }
        });
        root.addEventListener('keydown',e=>{if(e.key==='Escape'){pinned=null;hover=null;focused=null;apply();}});
        return {render};
    }
    const api={mount,sheetSvg,detailSvg,meta,fmt,sheetKeys,detailKeys,rowPositions,effectiveGap,rowGapKey,metaFor};
    if(typeof module!=='undefined'&&module.exports)module.exports=api;
    else global.GLLabelPreview=api;
})(typeof window!=='undefined'?window:globalThis);
