"""Mock AI adapts a real static HTML fixture; other frameworks fail explicitly."""
import json
import tarfile


def draft(context, work):
    app=context['app_path'];prefix='' if app=='.' else app+'/'
    entry=prefix+'index.html'
    unsupported={'summary':'모의 어댑터','supported':False,'unsupported_reason':'이 앱은 실제 AI 어댑터 작성이 필요합니다. 모의 생성은 원본 정적 HTML만 지원합니다.',
                 'install':'none','files':[],'screens':[],'build_commands':[],'original_entrypoints':[],'fixture_summary':'외부 API 사용 없음','limitations':[]}
    if entry not in {item['path'] for item in context['inventory']}:return unsupported
    with tarfile.open(work/'source.tar') as archive:
        html=archive.extractfile(entry).read().decode('utf8')
    # Mock adapter cannot faithfully support arbitrary source scripts.
    if '<script' in html.lower():return unsupported
    import re
    heading=re.search(r'<h1[^>]*>([^<]+)</h1>',html)
    if not heading:return unsupported
    title=heading.group(1)
    controls=[]
    for name in re.findall(r'<input[^>]+name=[\"\']([A-Za-z][A-Za-z0-9_-]*)[\"\']',html):
        controls.append({'id':'input-'+name,'label':name,'selector':'input[name="'+name+'"]','operations':['control','options','required']})
    bootstrap="""window.__studioMountOriginal=async()=>{document.body.innerHTML=window.__studioOriginal;};"""
    # Native baseline uses the same unmodified source body and local original assets.
    build="""import fs from 'node:fs';import path from 'node:path';
const out=process.env.STUDIO_OUT_DIR,app=process.env.STUDIO_APP_DIR;
fs.cpSync(app,out,{recursive:true});
let html=fs.readFileSync(path.join(app,'index.html'),'utf8');
const body=html.match(/<body[^>]*>([\\s\\S]*?)<\\/body>/i)?.[1]||'';
const script='<script>window.__studioOriginal='+JSON.stringify(body).replaceAll('<','\\\\u003c')+';'+%s+'</script>';
html=html.replace('</body>',script+'</body>');
fs.writeFileSync(path.join(out,'index.html'),html);fs.writeFileSync(path.join(out,'baseline.html'),html);
"""%json.dumps(bootstrap)
    return {**unsupported,'summary':'원본 정적 HTML과 CSS·자산을 그대로 사용하는 모의 어댑터','supported':True,'unsupported_reason':'',
            'files':[{'path':'build.mjs','content':build}],
            'screens':[{'id':'original-home','title':title,'path':entry,'kind':'page','route':'/','expected_text':title,
                        'elements':[{'id':'original-heading','label':title,'selector':'h1','operations':['label']},*controls]}],
            'build_commands':[['node','{adapter}/build.mjs']], 'original_entrypoints':[entry]}
