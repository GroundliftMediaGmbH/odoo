/* Standalone logic tests. Run: node tests/editor_regression.cjs [original.js] */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const script = path.join(__dirname, '../static/src/js/graphics_editor_standalone.js');
const pixels = new Uint8ClampedArray([40, 100, 210, 255, 40, 100, 210, 255, 190, 65, 20, 255, 40, 100, 210, 255]);
const workspace = { inert: false };
const root = { dataset: {posterId: '23'}, querySelectorAll: () => [], querySelector: () => workspace };
function makeVM(filename, original = false) {
    const document = { getElementById: id => id === 'gl-editor-root' ? root : null, createElement: () => ({ getContext: () => ({drawImage(){}, getImageData(){return { data: pixels };}}) }) };
    const env = {document, window: { location: {} }, console, setTimeout, clearTimeout, fetch: async () => { throw Error('unexpected network call'); }};
    const source = fs.readFileSync(filename, 'utf8');
    const exports = original ? 'extractDominantPaletteFromImage, normalizeGradientColor' : `state, normalizeVariant, freezeLayoutSnapshot, ensureVariant, ensureGlobalImageTransform, getImageTransform, setImageTransform, syncImageEditMode, saveCurrentTemplateDefaultsToOdoo, loadCurrentTemplateDefaultsFromOdoo, sourceImageSignature, legacySourceImageSignature, applyPaletteFromSourceImage, extractDominantPaletteFromImage, normalizeGradientColor, rgbToHsl, drawTitleSubtitleStack, drawParagraph, saveAll, flushBeforeLeave, saveSnapshot, hasUnsavedChanges, autosaveEditorState, outputsNeedRender, trackEdit, currentFilename, setTextStyle, getTextStyle, setMocks: (m) => { if (m.renderAllOutputs) renderAllOutputs=m.renderAllOutputs; if (m.loadImageCached) loadImageCached=m.loadImageCached; if (m.drawFitText) drawFitText=m.drawFitText; }`;
    vm.runInNewContext(source.replace(/\binit\(\);\s*\}\)\(\);\s*$/, `globalThis.test = {${exports}}; })();`), env);
    assert.ok(env.test, 'test injection failed');
    return env;
}
const env = makeVM(script), t = env.test, s = t.state;
const plain = x => JSON.parse(JSON.stringify(x));
const image = {offsetX: 120, offsetY: -10, scale: 1.4, rotation: 12};
const base = {offsetX: 0, offsetY: 0, scale: 1, rotation: 0};
const templates = ['kino','social_post','theater_konzert','design_element_square'].map(key => ({ key, name: key, output_suffix: key === 'kino' ? 'Kino' : key }));
s.data = {templates}; s.selectedTemplateKey = 'kino'; s.editorState = { globalImage: image, variants: { kino: { imageCustom:false, textStyles:{event_title:{dx:0,size:0,align:'auto'}}, divider:{width:42} }, social_post:{imageCustom:true,image:{...base,offsetX:99}} } };
s.fields = {output_filename: '20261204_Test_Kino.jpg', color_1:'#123456',color_2:'#234567',color_contrast:false,qr_url:'',ticket_price_text:'',admission_time_text:''}; s.loading=false;
t.freezeLayoutSnapshot();
assert.deepEqual(plain(t.getImageTransform('kino')), image);
assert.equal(t.getTextStyle('kino','event_title').dx,0);
assert.deepEqual(plain(t.ensureVariant('kino').divider), {dx:0,dy:0,width:42,height:0});
assert.equal(t.ensureVariant('design_element_square').imageCustom,true);
t.setImageTransform('kino',{...image,offsetX:333});
assert.equal(t.getImageTransform('kino').offsetX,333);
assert.equal(t.getImageTransform('social_post').offsetX,99);
assert.equal(t.getImageTransform('design_element_square').offsetX,0);
s.selectedTemplateKey='social_post'; t.syncImageEditMode(); assert.equal(s.imageEditMode,'local');
t.setImageTransform('social_post',{...image,offsetX:567});
assert.equal(t.getImageTransform('social_post').offsetX,567);
assert.equal(t.getImageTransform('kino').offsetX,333);
s.selectedTemplateKey='kino'; t.syncImageEditMode();
assert.equal(t.currentFilename('social_post'),'20261204_Test_social_post.jpg');
assert.equal(t.currentFilename('Kino'),'20261204_Test_Kino.jpg');
s.fields.output_filename='test.jpg'; assert.equal(t.currentFilename('Kino'),'test_Kino.jpg');
let captured;
env.fetch=async (url, opts) => { captured=JSON.parse(opts.body); return {ok:true,json:async()=>({ok:true})}; };
(async()=>{
    await t.saveCurrentTemplateDefaultsToOdoo();
    assert.equal(captured.defaults.image.offsetX,333);
    assert.equal(captured.defaults.imageCustom,false);
    env.fetch=async()=>({ok:true,json:async()=>({found:true,defaults:{image:{...base,offsetX:17},textStyles:{event_title:{dx:0,size:0}}}})});
    await t.loadCurrentTemplateDefaultsFromOdoo();
    assert.equal(t.getImageTransform('kino').offsetX,17);
    assert.equal(t.ensureVariant('kino').imageCustom,true);
    assert.equal(t.getImageTransform('social_post').offsetX,567);
    assert.equal(t.ensureGlobalImageTransform().offsetX,333);
    const normal=plain(t.extractDominantPaletteFromImage({width:2,height:2},false));
    const contrast=plain(t.extractDominantPaletteFromImage({width:2,height:2},true));
    assert.notDeepEqual(normal,contrast);
    if(process.argv[2]){
        const old=makeVM(process.argv[2],true).test;
        assert.deepEqual(normal,plain(old.extractDominantPaletteFromImage({width:2,height:2})));
        for(const color of [{r:0,g:100,b:200},{r:170,g:80,b:20},{r:120,g:120,b:120}]) for(const i of [0,1]) assert.equal(t.normalizeGradientColor(color,i,false),old.normalizeGradientColor(color,i));
    }
    s.sourceImageBase64='abcXYZ'; s.sourceImageFilename='test.jpg';
    t.setMocks({loadImageCached:async()=>({width:2,height:2})});
    assert.equal(await t.applyPaletteFromSourceImage({force:true}),true);
    assert.deepEqual([s.fields.color_1,s.fields.color_2],normal);
    s.fields.color_1='#123456'; s.editorState.paletteManual=true;
    assert.equal(await t.applyPaletteFromSourceImage(),false); assert.equal(s.fields.color_1,'#123456');
    s.fields.color_contrast=true;
    await t.applyPaletteFromSourceImage({force:true}); assert.deepEqual([s.fields.color_1,s.fields.color_2],contrast);
    s.sourceImageBase64='abcXYA'; await t.applyPaletteFromSourceImage(); assert.equal(s.editorState.paletteSourceImageSignature,t.sourceImageSignature());
    const drawn=[];
    t.setMocks({drawFitText:(...args)=>drawn.push(args.slice(1))});
    t.setTextStyle('theater_konzert','event_title',{dx:20,dy:10,size:54,font:'light',align:'right'});
    t.setTextStyle('theater_konzert','event_subtitle',{dx:-5,dy:11,size:24,font:'bold',align:'center'});
    t.drawTitleSubtitleStack({}, {x:100,y:50,width:400,height:200}, 'Title','Subtitle',{templateKey:'theater_konzert'});
    assert.equal(drawn[0][1].x,120);assert.equal(drawn[0][1].y,60);assert.match(drawn[0][2],/^300 54px/);assert.equal(drawn[0][3],'right');assert.equal(drawn[0][4].minSize,54);
    assert.equal(drawn[1][1].x,95);assert.match(drawn[1][2],/^700 24px/);assert.equal(drawn[1][3],'center');
    t.drawParagraph({},'summary',{x:0,y:0,width:500,height:300},'300 34px Rubik',{align:'right'});assert.equal(drawn[2][3],'right');
    // Server confirmation, serialized autosave/manual save, and failure protection.
    let renders=0, writes=[];
    t.setMocks({renderAllOutputs:async()=>{renders++;return {kino:{filename:'test_Kino.jpg',data:'data:image/jpeg;base64,xxx',template_name:'Kino'}};}});
    env.fetch=async (url,opts)=>{ const {params}=JSON.parse(opts.body);if(params.method==='save_editor_data')writes.push(params.args);return{ok:true,json:async()=>({result:params.method==='generate_qr_base64'?'':true})};};
    s.fields.output_filename='test_Kino.jpg'; s.fields.ticket_price_text='';s.fields.admission_time_text='';s.lastSavedSnapshot='';s.hasRenderedOutputs=true;
    const [auto, manual]=await Promise.all([t.saveAll(false,false,true),t.saveAll(false,true)]);
    assert.equal(auto,true); assert.equal(manual,true); assert.equal(writes.length,2);assert.equal(renders,2);
    assert.equal(writes[0][1].ticket_price_text,'');assert.equal(writes[0][1].admission_time_text,'');assert.ok(writes[0][3].kino.data);
    assert.equal(t.hasUnsavedChanges(),false);
    s.fields.event_title='Edited'; assert.equal(await t.flushBeforeLeave(),true);assert.equal(writes.at(-1)[1].event_title,'Edited');
    env.fetch=async()=>({ok:true,json:async()=>({error:{message:'Offline test'}})});
    s.fields.event_title='Unsaved';assert.equal(await t.flushBeforeLeave(),false);assert.equal(t.hasUnsavedChanges(),true);
    // No auto-render of a brand new image-less record.
    s.hasRenderedOutputs=false;s.sourceImageBase64='';s.lastSavedSnapshot='';writes=[];
    env.fetch=async(url,opts)=>{writes.push(JSON.parse(opts.body).params.args);return {ok:true,json:async()=>({result:true})};};
    assert.equal(await t.saveAll(false,false,true),true);assert.equal(writes[0][2],false);assert.equal(writes[0][3],false);
    // Hotfix: layout-only autosave, an idle JPG pass, unlocked UI during slow RPC,
    // cancellation on edit mid-render, and no loss of edits during network upload.
    s.sourceImageBase64='abcXYZ';s.hasRenderedOutputs=true;s.lastRenderedSnapshot='';s.lastSavedSnapshot='';s.lastActivity=0;writes=[];renders=0;
    env.fetch=async (url,opts)=>{const {params}=JSON.parse(opts.body);if(params.method==='save_editor_data')writes.push(params.args);return{ok:true,json:async()=>({result:params.method==='generate_qr_base64'?'':true})};};
    await t.autosaveEditorState();
    assert.equal(renders,0);assert.equal(writes.length,1);assert.equal(writes[0][3],false);
    assert.equal(writes[0][1].editor_state.outputsPending,true);assert.equal(t.outputsNeedRender(),true);
    assert.equal(workspace.inert,false);
    await t.autosaveEditorState();
    assert.equal(renders,1);assert.equal(writes.length,2);assert.equal(writes[1][1].editor_state.outputsPending,false);
    assert.equal(Object.hasOwn(writes[1][1],'source_image'),false,'unchanged source binary must not be sent again');
    assert.equal(t.hasUnsavedChanges(),false);
    // Simulate an edit while the server is still processing the layout save.
    let release, started;
    const savingStarted=new Promise(resolve=>started=resolve);
    env.fetch=async (url,opts)=>{const args=JSON.parse(opts.body).params.args;writes.push(args);started();await new Promise(resolve=>release=resolve);return{ok:true,json:async()=>({result:true})};};
    s.fields.event_title='Before RPC';s.lastActivity=0;
    const slow=t.autosaveEditorState();await savingStarted;
    assert.equal(s.saving,true);assert.equal(workspace.inert,false);
    const edit=t.trackEdit(()=>{s.fields.event_title='Edited during RPC';s.selectedTemplateKey='social_post';});
    await edit();release();await slow;
    assert.equal(s.selectedTemplateKey,'social_post');assert.equal(s.fields.event_title,'Edited during RPC');
    assert.equal(t.hasUnsavedChanges(),true);assert.equal(JSON.parse(s.lastSavedSnapshot).event_title,'Before RPC');
    // Save newer parameters, then begin an output pass. A format change while rendering
    // must cancel the entire JPG batch, with no RPC containing mixed versions.
    env.fetch=async (url,opts)=>{const {params}=JSON.parse(opts.body);if(params.method==='save_editor_data')writes.push(params.args);return{ok:true,json:async()=>({result:params.method==='generate_qr_base64'?'':true})};};
    s.lastActivity=0;await t.autosaveEditorState();
    let entered, resume;
    const renderingStarted=new Promise(resolve=>entered=resolve);
    t.setMocks({renderAllOutputs:async(check)=>{entered();await new Promise(resolve=>resume=resolve);check();return {kino:{filename:'test_Kino.jpg',data:'data:image/jpeg;base64,xxx'}};}});
    const beforeWrites=writes.length;
    const exporting=t.autosaveEditorState();await renderingStarted;
    assert.equal(workspace.inert,false);assert.equal(s.saving,true);
    await t.trackEdit(()=>{s.selectedTemplateKey='kino';s.fields.event_title='Edited during rendering';})();
    resume();await exporting;
    assert.equal(writes.length,beforeWrites,'cancelled batch must not upload');
    assert.equal(t.hasUnsavedChanges(),true);assert.equal(s.saving,false);assert.equal(workspace.inert,false);
    t.setMocks({renderAllOutputs:async(check)=>{check();return {kino:{filename:'test_Kino.jpg',data:'data:image/jpeg;base64,xxx'}};}});
    s.lastActivity=0;await t.autosaveEditorState();await t.autosaveEditorState();
    assert.equal(writes.at(-1)[1].event_title,'Edited during rendering');assert.equal(writes.at(-1)[1].editor_state.outputsPending,false);assert.equal(t.hasUnsavedChanges(),false);
    // Simulate reopening a saved layout with the durable JPG pending marker.
    s.lastRenderedSnapshot='';s.lastActivity=0;assert.equal(t.outputsNeedRender(),true);
    await t.autosaveEditorState();assert.equal(t.hasUnsavedChanges(),false);
    console.log('PASS: original regression suite + two-stage autosave, interactive UI during slow RPC/render, stale batch cancellation, dirty-state retention, pending JPG recovery, unchanged binary omission');
})().catch(err=>{console.error(err);process.exitCode=1;});
