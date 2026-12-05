"""Static UI extraction and backward-compatible screen contracts."""
import pytest
from pydantic import ValidationError
from app.repository_ui import bind_repository_ui, extract_repository_ui, valid_presentation_edit
from app.schema import Block, Screen
from app import worker
from test_source_planning import repos, git, register, queue, source_body, start
from app.repositories import process_analysis
from test_studio import bundle


def analysis():
    return {"files": {
        "frontend/src/layout/components/AppSidebar.tsx": "export const AppSidebar = () => null",
        "frontend/src/layout/components/AppTabs.tsx": "export const AppTabs = () => null",
        "frontend/src/layout/components/MainContentTemplate.tsx": "export const MainContentTemplate = () => null",
        "frontend/src/shared/DataGrid.tsx": "export const DataGrid = () => null",
        "frontend/src/features/ORD/ORD0001.tsx": '''
          throw new Error("must never run");
          const columns = [
            { header: "상품", width: 180 },
            { header: "발주 수량", width: 90 }
          ];
          export const ORD0001 = () => <MainContentTemplate title="발주 관리 (ORD0001)"
            searchArea={<TextInput label="상품명" />}><DataGrid columns={columns}/></MainContentTemplate>;
        ''',
        "frontend/src/features/components/NotAScreen.tsx": '<MainContentTemplate title="발주 팝업"/>',
    }}


def test_matching_screen_is_literal_bounded_hint_not_execution():
    ui = extract_repository_ui(analysis(), "ORD0001 발주 수량 변경")
    assert ui["coverage"] == "matched_source"
    assert ui["shell"] == "sidebar" and ui["tabs"]
    assert len(ui["screens"]) == 1
    page = ui["screens"][0]
    assert page["screen_id"] == "ORD0001"
    assert page["columns"] == ["상품", "발주 수량"]
    assert page["column_widths"] == [180, 90]
    assert page["input_labels"] == ["상품명"]
    assert "must never run" not in str(ui)


def test_missing_business_screen_does_not_claim_restoration():
    ui = extract_repository_ui(analysis(), "마감실적 데이터 생성")
    assert ui["screens"] == []
    assert ui["coverage"] == "common_layout_only"
    assert extract_repository_ui({"files": {}}, "발주")["coverage"] == "unavailable"


def test_screen_and_column_limits_and_dynamic_labels():
    files = {f"src/features/X{i}.tsx": '<MainContentTemplate title="상품 관리"><TextInput label={computed}/></MainContentTemplate>' for i in range(100)}
    ui = extract_repository_ui({"files": files}, "상품 관리")
    assert len(ui["screens"]) == 6
    assert all(s["input_labels"] == [] for s in ui["screens"])


def test_multiple_grids_keep_their_own_columns_and_unknown_widths():
    text = '''const masterColumns = [{header: "코드", width: 150}, {header: "명칭"}];
      const detailColumns = [{header: "상태", width: 80}];
      export const X = () => <MainContentTemplate title="공통코드 관리"><DataGrid columns={masterColumns}/><DataGrid columns={detailColumns}/></MainContentTemplate>;'''
    ui = extract_repository_ui({"files": {"src/features/X.tsx": text}}, "공통코드")
    page = ui["screens"][0]
    assert page["grid_count"] == 2
    assert page["columns"] == []
    assert [{k: g[k] for k in ("name", "columns", "column_widths")} for g in page["table_groups"]] == [
        {"name": "masterColumns", "columns": ["코드", "명칭"], "column_widths": []},
        {"name": "detailColumns", "columns": ["상태"], "column_widths": [80]},
    ]


def test_old_screen_still_loads_and_new_widths_reject_scripts():
    old = {"id": "screen-1", "node_id": "node-1", "title": "발주", "device": "desktop", "blocks": []}
    assert Screen.model_validate(old).layout == "form"
    assert Screen.model_validate({**old, "layout": "master_detail"}).layout == "master_detail"
    block = {"id": "block-1", "type": "table", "label": "대상", "content": "", "target_screen_id": None,
             "columns": ["상품", "수량"], "rows": [["가상 상품", "3"]], "column_widths": [180, 90]}
    assert Block.model_validate(block).column_widths == [180, 90]
    for widths in ([100], [0, 90], [180, 801], ["alert(1)", 90]):
        with pytest.raises(ValidationError):
            Block.model_validate({**block, "column_widths": widths})
    assert len(Block.model_validate({**block, "columns": [str(i) for i in range(30)], "rows": [], "column_widths": []}).columns) == 30


def test_worker_passes_pinned_hints_and_resumes_without_reextracting(client, repos, monkeypatch):
    root = repos / "alpha"
    screen_path = root / "frontend/src/features/ORD/ORD0001.tsx"
    screen_path.parent.mkdir(parents=True)
    screen_path.write_text(analysis()["files"]["frontend/src/features/ORD/ORD0001.tsx"])
    git(root, "add", ".")
    git(root, "commit", "-qm", "screen fixture")
    source = register(client, "alpha")
    snap = queue(client, source)
    process_analysis(snap["id"])
    pid = start(client, {**source_body(source, snap), "idea": "ORD0001 발주 수량 변경"})
    calls = []
    original = worker.generate

    def capture(stage, context, job):
        calls.append((stage, context.get("repository_ui")))
        result, usage = original(stage, context, job)
        if stage == "wireframes":
            page = next(s for s in result["screens"] if any(b["type"] == "input" for b in s["blocks"]))
            page["source_screen_id"] = "ORD0001"
            element = next(e for e in context["repository_ui"]["screens"][0]["elements"] if e["type"] == "input")
            next(b for b in page["blocks"] if b["type"] == "input")["source_element_id"] = element["element_id"]
        return result, usage

    monkeypatch.setattr(worker, "generate", capture)
    job = bundle(client, pid)["job"]
    worker.process(job["id"])
    pending = bundle(client, pid)["job"]
    assert pending["status"] == "awaiting_answers"
    pinned = pending["partial"]["repository_ui"]
    assert pinned["screens"][0]["screen_id"] == "ORD0001"

    def unexpected(*args):
        raise AssertionError("resume must reuse its frozen UI hints")

    monkeypatch.setattr(worker, "extract_repository_ui", unexpected)
    response = client.post(f"/api/projects/{pid}/jobs/{job['id']}/answers", json={
        "base_version": 0, "answers": {q["key"]: "" for q in pending["questions"]},
    })
    assert response.status_code == 200
    worker.process(job["id"])
    assert bundle(client, pid)["job"]["status"] == "waiting_review"
    assert any(stage == "wireframes" and hints == pinned for stage, hints in calls)
    candidate = bundle(client, pid)["proposal"]["candidate"]
    bound = next(s for s in candidate["screens"] if s.get("source_screen_id") == "ORD0001")
    assert bound["presentation"]["coverage"] == "matched_source"
    assert next(b for b in bound["blocks"] if b.get("source_element_id"))["region"] == "filters"
    assert client.post(f"/api/projects/{pid}/proposals", json={"base_version":0, "snapshot":{
        **candidate, "screens":[{**s,"source_screen_id":"made-up"} if s["id"] == bound["id"] else s for s in candidate["screens"]],
    }}).status_code == 422


def rich_analysis():
    return {"files": {
        "src/theme.ts": '''export const theme = createTheme({primaryColor: "brand", colors: {
          brand: ["#111111", "#222222", "#333333", "#444444", "#555555", "#666666", "#123456"]},
          fontFamily: "Arial, sans-serif"});''',
        "src/app.css": ':root { --primary: #654321; --background: #fff; --spacing: 8px; --radius: 2px; --text: #172033; } .unrelated { color: #ffffff; }',
        "src/layout/MainLayout.tsx": '<AppShell header={{height:48}} navbar={{width:260}}/>',
        "src/layout/AppSidebar.tsx": '<aside style={{backgroundColor:"#eee",color:"#172033"}}/>',
        "src/layout/AppTabs.tsx": '<Box style={{height:38}}/>',
        "src/features/columns.ts": 'export const leftColumns = [{header:"코드",width:140}]; export const rightColumns = [{header:"상태",width:80}]; function Hidden(){const leftColumns=[{header:"숨긴 열",width:80}];}',
        "src/features/X.tsx": '''import { leftColumns as master, rightColumns } from "./columns";
          import { MainContentTemplate as Page } from "../layout/MainContentTemplate";
          const options = ["사용", "미사용"];
          const modal = <TextInput label="숨긴 모달 입력"/>;
          export const X = () => <Page title="공통코드 관리"
            searchArea={<SimpleGrid cols={3}><TextInput label="검색어" w={180}/><Select label="상태" data={options}/><TextInput label={computed}/></SimpleGrid>}
            detailArea={<NumberInput label="수량"/>} actions={<Button variant="outline">조회</Button>}>
            <Box style={{display:"flex",flexDirection:"row"}}>
              <DataGrid columns={master}/><DataGrid columns={rightColumns}/>
            </Box></Page>;''',
        "src/layout/MainContentTemplate.tsx": '<Stack style={{gap:10}}/>',
    }}


def test_ast_resolves_imports_regions_styles_and_excludes_hidden_or_dynamic_controls():
    hints = extract_repository_ui(rich_analysis(), "X 공통코드 관리")
    page = hints["screens"][0]
    assert page["input_labels"] == ["검색어", "상태", "수량"]
    assert page["unresolved_elements"] == 1
    assert [g["columns"] for g in page["table_groups"]] == [["코드"], ["상태"]]
    assert [g["column_widths"] for g in page["table_groups"]] == [[140], [80]]
    assert [(e["label"], e["region"]) for e in page["elements"][:4]] == [
        ("검색어", "filters"), ("상태", "filters"), ("수량", "detail"), ("조회", "actions")]
    assert page["elements"][1]["presentation"]["options"] == ["사용", "미사용"]
    p = page["presentation"]
    assert p["panels"] == "horizontal" and p["filter_columns"] == 3
    assert p["style"]["sidebar_width"] == 260 and p["style"]["header_height"] == 48
    assert p["style"]["font"] == "sans" and p["style"]["text"] == "#172033"
    assert p["style"]["primary"] == "#654321"  # Explicit global token precedes theme palette fallback.


def test_named_screen_is_ranked_before_the_eighty_file_budget():
    files = {f"src/features/A{i:03}.tsx": '<MainContentTemplate title="다른 화면"/>' for i in range(100)}
    files["src/features/ZZZ9999.tsx"] = '<MainContentTemplate title="최종 화면"/>'
    assert extract_repository_ui({"files": files}, "ZZZ9999")["screens"][0]["screen_id"] == "ZZZ9999"
    files["src/features/ZZZ9999.tsx"] = '''const hiddenColumns=[{header:"숨긴 열",width:100}];
       export const ZZZ9999=()=> <MainContentTemplate title="최종 화면"><DataGrid columns={dynamic()}/></MainContentTemplate>;'''
    page = extract_repository_ui({"files": files}, "ZZZ9999")["screens"][0]
    assert page["table_groups"] == [] and page["unresolved_elements"] == 1


def test_configured_theme_seed_is_read_without_running_color_generation():
    files = {"src/theme.ts": '''function configureTheme(seed: string) {
        const generated = generateColors(seed);
        return createTheme({primaryColor: "brand", colors: {brand: generated}});
      }
      export const theme = configureTheme("#123456");'''}
    hints = extract_repository_ui({"files": files}, "없는 화면")
    assert hints["presentation"]["style"]["primary"] == "#123456"
    assert hints["coverage"] == "common_layout_only"
    files["src/theme.ts"] = files["src/theme.ts"].replace('brand: generated', 'brand: unknown')
    assert "primary" not in extract_repository_ui({"files": files}, "없는 화면")["presentation"]["style"]


def test_grid_constants_use_their_lexical_scope_and_ignore_dynamic_spreads():
    files = {"src/features/X.tsx": '''const columns=[{header:"전역",width:80}];
      export function X(){ const columns=[{header:"본문",width:120}];
        return <MainContentTemplate title="범위 관리"><DataGrid columns={columns}/></MainContentTemplate>; }
      function Hidden(){ const columns=[{header:"숨김",width:90}]; return <DataGrid columns={columns}/>; }
    '''}
    assert extract_repository_ui({"files":files}, "범위 관리")["screens"][0]["columns"] == ["본문"]
    files["src/features/X.tsx"] = files["src/features/X.tsx"].replace('header:"본문",width:120', 'header:"본문",width:120,...dynamic')
    assert extract_repository_ui({"files":files}, "범위 관리")["screens"][0]["table_groups"] == []


def test_presentation_binding_checks_provenance_and_keeps_unrelated_screen():
    hints = extract_repository_ui(rich_analysis(), "공통코드")
    source = hints["screens"][0]
    element = source["elements"][0]
    old = {"id":"screen-old", "node_id":"node-old", "title":"다른 화면", "device":"desktop", "blocks":[]}
    screen = {"id":"screen-new", "node_id":"node-new", "title":"공통코드", "device":"desktop", "source_screen_id":"X",
              "blocks":[{"id":"block-1", "type":"input", "label":"검색어", "content":"", "target_screen_id":None,
                         "source_element_id":element["element_id"], "presentation":{"width":799}}]}
    result = bind_repository_ui({"screens":[old,screen]}, hints, {"screens":[old]})
    assert result["screens"][0] == old
    bound = result["screens"][1]
    assert bound["presentation"] == source["presentation"]
    assert bound["blocks"][0]["presentation"]["width"] == 180
    assert bound["blocks"][0]["region"] == "filters"
    normalized = {"screens": [Screen.model_validate(s).model_dump() for s in result["screens"]]}
    assert bind_repository_ui(normalized, hints, result) == result
    assert valid_presentation_edit(normalized, result)
    custom = {"screens":[{**bound,"blocks":[{**bound["blocks"][0],"type":"text","source_element_id":None,"presentation":None}]}]}
    assert valid_presentation_edit(custom, result)
    custom["screens"][0]["blocks"][0]["source_element_id"] = element["element_id"]
    assert not valid_presentation_edit(custom, result)
    assert valid_presentation_edit(result, result)
    changed = {"screens":[{**bound,"presentation":None}]}
    assert not valid_presentation_edit(changed, result)
    for reference, block_reference in [("made-up", element["element_id"]), ("X", "not-on-screen")]:
        screen["source_screen_id"] = reference
        screen["blocks"][0]["source_element_id"] = block_reference
        with pytest.raises(RuntimeError):
            bind_repository_ui({"screens":[screen]}, hints)
    assert bind_repository_ui({"screens":[screen]}, {"version":"repository-ui.v1"}) == {"screens":[screen]}


def test_source_style_and_control_contract_rejects_css_and_oversized_values():
    from app.schema import ScreenPresentation, BlockPresentation
    for style in ({"primary":"url(javascript:alert(1))"}, {"sidebar_width":9000}, {"font":"remote-font"}):
        with pytest.raises(ValidationError):
            ScreenPresentation.model_validate({"coverage":"matched_source", "style":style})
    with pytest.raises(ValidationError):
        BlockPresentation.model_validate({"control":"script"})


def test_shared_presentation_keeps_display_values_without_source_references(client):
    import json
    from app.shared_api import public_snapshot
    from test_studio import generated
    _, result = generated(client)
    snapshot = result["proposal"]["candidate"]
    screen = snapshot["screens"][0]
    screen["source_screen_id"] = "internal-screen"
    screen["presentation"] = {"coverage":"matched_source", "style":{"primary":"#123456"}}
    screen["blocks"][0]["source_element_id"] = "internal-element"
    shared = public_snapshot(snapshot, {"idea":"example"})
    assert shared["screens"][0]["presentation"]["style"]["primary"] == "#123456"
    assert "internal-" not in json.dumps(shared)
