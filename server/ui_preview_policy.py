"""Shared generation contract for XML UI editing, independent of an app's domain."""

XML_UI_PREVIEW_POLICY = """## XML 기반 수정 도구에서 확인 가능한 UI

- 이번 실험의 UI 수정이 가능하도록, 기능을 유지하면서 런타임에만 생성되는 화면 요소를 최소화한다. 주요 화면 구조, 버튼, 입력란, 제목, 상태 문구와 기능 메뉴는 표준 Android Views/XML에 선언하고 각각 안정적인 android:id를 부여한다.
- Kotlin에서 Button/TextView/레이아웃을 직접 만들어 addView로 주요 화면을 구성하기보다 XML을 inflate하고 데이터·상태·이벤트만 연결한다. 목록은 RecyclerView와 재사용 가능한 item XML을 사용한다. 실제 데이터가 늘어나는 동작과 성능은 보존한다.
- 일반 UI를 Canvas, WebView HTML, OpenGL, 커스텀 View 하나로 통째로 그리지 않는다. 표준 View의 배경·shape/vector drawable·레이아웃으로 표현 가능한 것은 해당 방식으로 구현한다. 지도·차트·카메라·3D 등 핵심 기능에 실제로 필요한 동적 렌더링은 유지하고, 조작 버튼·설정·제목·설명은 그 영역 밖의 XML View로 분리한다.
- 데이터나 특정 상태에서만 보이는 XML 요소에는 tools:visibility="visible", tools:text, tools:hint, tools:src 등 디자인 미리보기 속성을 제공한다. 필요한 xmlns:tools="http://schemas.android.com/tools"를 선언한다. tools 속성은 편집용 예시이며 런타임 조건·실제 데이터·사용자 동작을 변경하는 데 사용하지 않는다.
- RecyclerView에는 tools:listitem="@layout/실제_item_리소스명"과 적절한 tools:itemCount(보통 2~3)를 명시한다. item XML의 동적 문구·이미지도 tools 속성으로 의미 있는 예시를 제공한다. 존재하지 않는 리소스를 참조하지 않는다.
- 배타적인 여러 화면 상태를 한 화면에 겹쳐 모두 노출하지 않는다. 상태별 화면 구조가 크게 다르면 별도 XML이나 재사용 가능한 include/item XML로 분리하고, 각 레이아웃에 올바른 미리보기를 제공한다.
- 커스텀 컨테이너가 꼭 필요하면 주요 하위 View를 XML에 보존하고 표준 부모 클래스를 명확하게 사용한다. 수정 도구가 보여주기 어렵다는 이유로 요청한 센서·실시간 동작·데이터 조회·애니메이션·입출력 기능을 없애거나 가짜 데이터로 대체하지 않는다.
- 새 앱뿐 아니라 후속 수정에도 위 원칙을 적용한다. 기존 앱의 동작·데이터·화면 흐름을 보존하며 수정하는 부분의 편집 가능성을 높인다. 미리보기는 실행 결과가 아니므로 실제 기능 구현과 검증도 별도로 완료한다.
"""
