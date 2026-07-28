"""Lớp API làm việc với Business Manager của Facebook.

Module này thuần logic mạng — không in ra màn hình, không chứa cookie thật,
không phụ thuộc GUI. Mọi lỗi từ phía Facebook đều được ném ra dưới dạng
:class:`FacebookApiError` để tầng trên (worker / UI) hiển thị cho người dùng.
"""

from __future__ import annotations

import json
import re
import threading
from typing import Any, Callable, Iterable, Sequence

import requests

__all__ = [
    "FacebookApiError",
    "get_info_token",
    "get_list_business_manager",
    "get_list_group_bm",
    "get_list_fanpage_bm",
    "create_group_bm",
    "share_page_to_group_bm",
    "remove_group_bm",
    "get_list_partner_bm",
    "share_page_partner_bm",
    "remove_partner_bm",
    "extract_c_user",
    "extract_b_user",
    "extract_i_user",
    "parse_page_ids",
    "convert_to_cookies_page",
]


BASE_URL = "https://business.facebook.com"
GRAPHQL_URL = f"{BASE_URL}/api/graphql/"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/150.0.0.0 Safari/537.36"
)
DEFAULT_TIMEOUT = 30
PAGE_SIZE = 100

# doc_id của từng GraphQL query — gom một chỗ để khi Facebook đổi thì sửa nhanh.
DOC_IDS = {
    "list_bm": "26936402856055058",
    "list_group": "27998694056394143",
    "list_page": "37296703903261305",
    "create_group": "9681139855337189",
    "add_assets": "26912332965057029",
    "remove_group": "24098009339804395",
    "list_partner": "27822576220705255",
    "share_partner": "36834848439495175",
    "remove_partner": "27615008214806364",
}

#: Bộ quyền mặc định gán kèm page khi chia sang BM đối tác (task ID của Facebook,
#: đúng bằng bộ mà giao diện web gửi khi tick "toàn quyền" cho trang).
PARTNER_PAGE_TASKS = [
    "461340961883703",
    "556750461849806",
    "696659004201852",
    "275298030109664",
    "270956550540539",
    "794616964377599",
    "997951390947110",
    "967977242754531",
    "1370797498202499",
    "2565488997052663",
]


class FacebookApiError(RuntimeError):
    """Lỗi trả về từ Facebook: cookie chết, checkpoint, hết quyền, sai tham số..."""


# --------------------------------------------------------------------------- #
# Hạ tầng dùng chung
# --------------------------------------------------------------------------- #

_local = threading.local()


def _http() -> requests.Session:
    """Mỗi luồng dùng một ``requests.Session`` riêng (giữ keep-alive, an toàn)."""
    session = getattr(_local, "session", None)
    if session is None:
        session = requests.Session()
        _local.session = session
    return session


def _compute_jazoest(fb_dtsg: str) -> str:
    """jazoest = '2' + tổng mã ASCII các ký tự của fb_dtsg (Facebook tính y hệt)."""
    return "2" + str(sum(ord(c) for c in fb_dtsg))


def _headers(cookies: str, friendly_name: str, lsd: str, referer: str | None = None) -> dict:
    """Header chuẩn cho mọi request GraphQL trên business.facebook.com."""
    headers = {
        "accept": "*/*",
        "accept-language": "en-US,en;q=0.9,vi;q=0.8",
        "content-type": "application/x-www-form-urlencoded",
        "origin": BASE_URL,
        "priority": "u=1, i",
        "sec-ch-prefers-color-scheme": "light",
        "sec-ch-ua": '"Not;A=Brand";v="8", "Chromium";v="150", "Google Chrome";v="150"',
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": '"Windows"',
        "sec-fetch-dest": "empty",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "same-origin",
        "user-agent": USER_AGENT,
        "x-asbd-id": "359341",
        "x-fb-friendly-name": friendly_name,
        "x-fb-lsd": lsd,
        "Cookie": cookies,
    }
    if referer:
        headers["referer"] = referer
    return headers


def _base_payload(
    user_id: str,
    info_token: dict,
    friendly_name: str,
    variables: dict,
    doc_id: str,
    extra: dict | None = None,
) -> dict:
    """Payload chung; ``variables`` truyền vào dạng dict rồi tự serialize sang JSON."""
    payload = {
        "av": user_id,
        "__aaid": "0",
        "__user": user_id,
        "__a": "1",
        "dpr": "1",
        "__ccg": "EXCELLENT",
        "__comet_req": "11",
        "fb_dtsg": info_token["fb_dtsg"],
        "jazoest": info_token["jazoest"],
        "lsd": info_token["lsd"],
        "__spin_b": "trunk",
        "__jssesw": "1",
        "fb_api_caller_class": "RelayModern",
        "fb_api_req_friendly_name": friendly_name,
        "server_timestamps": "true",
        "variables": json.dumps(variables, ensure_ascii=False, separators=(",", ":")),
        "doc_id": doc_id,
    }
    if extra:
        payload.update(extra)
    return payload


def _parse_response(text: str) -> dict:
    """Bóc tiền tố ``for (;;);``, lấy dòng JSON đầu tiên và soi lỗi GraphQL."""
    cleaned = re.sub(r"^for\s*\(;;\);", "", text.strip())
    first_line = cleaned.splitlines()[0] if cleaned else ""
    try:
        data = json.loads(first_line)
    except json.JSONDecodeError as exc:
        snippet = cleaned[:200].replace("\n", " ")
        raise FacebookApiError(f"Phản hồi không phải JSON hợp lệ: {snippet}") from exc

    if not isinstance(data, dict):
        raise FacebookApiError("Phản hồi không đúng định dạng mong đợi.")

    errors = data.get("errors")
    if errors:
        first = errors[0] if isinstance(errors, list) and errors else {}
        message = (
            first.get("summary")
            or first.get("message")
            or first.get("description")
            or "Facebook trả về lỗi không rõ nguyên nhân."
        )
        raise FacebookApiError(str(message))

    if data.get("error"):
        raise FacebookApiError(str(data.get("errorSummary") or data["error"]))

    return data


def _post(cookies: str, payload: dict, headers: dict, timeout: int | None = None) -> dict:
    """POST tới GraphQL endpoint và trả về JSON đã kiểm tra lỗi.

    ``timeout=None`` sẽ đọc :data:`DEFAULT_TIMEOUT` tại thời điểm gọi, nhờ vậy
    thay đổi trong tab Cài đặt có hiệu lực ngay.
    """
    try:
        response = _http().post(
            GRAPHQL_URL, headers=headers, data=payload, timeout=timeout or DEFAULT_TIMEOUT
        )
    except requests.RequestException as exc:
        raise FacebookApiError(f"Lỗi kết nối tới Facebook: {exc}") from exc

    if response.status_code >= 400:
        raise FacebookApiError(f"HTTP {response.status_code} từ Facebook.")

    return _parse_response(response.text)


def _deep_find(obj: Any, key: str) -> Any:
    """Tìm giá trị đầu tiên của ``key`` ở bất kỳ độ sâu nào trong JSON lồng nhau.

    Cấu trúc GraphQL của Facebook hay đổi vị trí trường tên, nên tìm theo tên
    khoá bền hơn là hard-code đường dẫn.
    """
    if isinstance(obj, dict):
        if key in obj and obj[key] is not None:
            return obj[key]
        for value in obj.values():
            found = _deep_find(value, key)
            if found is not None:
                return found
    elif isinstance(obj, list):
        for item in obj:
            found = _deep_find(item, key)
            if found is not None:
                return found
    return None


def _asset_name(edge: dict, fallback: str) -> str:
    """Rút tên hiển thị của một asset (page / group) từ edge GraphQL."""
    for key in ("business_object_name", "name", "page_name", "title"):
        value = _deep_find(edge, key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return fallback


# --------------------------------------------------------------------------- #
# Tiện ích cookie
# --------------------------------------------------------------------------- #

def extract_c_user(cookie_string: str) -> str:
    """UID của user (``c_user``) trong chuỗi cookie."""
    match = re.search(r"c_user=(\d+)", cookie_string or "")
    return match.group(1) if match else ""


def extract_i_user(cookie_string: str) -> str:
    """UID của page (``i_user``) trong chuỗi cookie."""
    match = re.search(r"i_user=(\d+)", cookie_string or "")
    return match.group(1) if match else ""


def extract_b_user(cookie_string: str) -> str:
    """UID business (``b_user``); nếu không có thì lấy ``c_user``."""
    match = re.search(r"b_user=(\d+)", cookie_string or "")
    if match:
        return match.group(1)
    return extract_c_user(cookie_string)


def convert_to_cookies_page(cookies: str, page_id: str) -> str:
    """Ghép ``i_user`` để thao tác dưới danh nghĩa một page."""
    return f"i_user={page_id};{cookies}"


def parse_page_ids(raw: str | Iterable[Any]) -> list[str]:
    """Chuẩn hoá đầu vào ID page: chuỗi nhiều dòng / phẩy / list -> list ID duy nhất.

    Giữ nguyên thứ tự xuất hiện và loại bỏ trùng lặp trong cùng một danh sách.
    """
    if isinstance(raw, str):
        candidates = re.split(r"[\s,;|]+", raw)
    else:
        candidates = [str(item) for item in raw]

    seen: set[str] = set()
    result: list[str] = []
    for item in candidates:
        page_id = re.sub(r"\D", "", str(item).strip())
        if page_id and page_id not in seen:
            seen.add(page_id)
            result.append(page_id)
    return result


# --------------------------------------------------------------------------- #
# Token
# --------------------------------------------------------------------------- #

#: Vị trí fb_dtsg thay đổi tuỳ phiên bản trang, thử lần lượt cho tới khi khớp.
_DTSG_PATTERNS = (
    r'\["DTSGInitialData",\[\],\{"token":"(.*?)"',
    r'"DTSGInitData",\[\],\{"token":"(.*?)"',
    r'name="fb_dtsg"\s+value="(.*?)"',
    r'"async_get_token":"(.*?)"',
)


def _first_match(html: str, patterns: tuple[str, ...]) -> str | None:
    """Giá trị khớp đầu tiên và khác rỗng trong danh sách regex."""
    for pattern in patterns:
        match = re.search(pattern, html)
        if match and match.group(1):
            return match.group(1)
    return None


def get_info_token(cookie_string: str, timeout: int | None = None) -> dict:
    """Lấy ``fb_dtsg``, ``lsd``, ``jazoest`` tương ứng với cookie.

    Raises:
        FacebookApiError: cookie sai định dạng, đã chết hoặc đang bị checkpoint.
    """
    if not extract_c_user(cookie_string):
        raise FacebookApiError("Cookie không hợp lệ: không tìm thấy 'c_user'.")

    try:
        # KHÔNG gửi user-agent ở đây: facebook.com trả HTTP 400 khi thấy UA trình
        # duyệt mà thiếu bộ header client-hints đi kèm. Để trống thì trả 200 bình
        # thường. (Endpoint GraphQL thì ngược lại, vẫn cần UA.)
        response = _http().get(
            "https://www.facebook.com/",
            headers={"cookie": cookie_string},
            timeout=timeout or DEFAULT_TIMEOUT,
        )
    except requests.RequestException as exc:
        raise FacebookApiError(f"Không truy cập được facebook.com: {exc}") from exc

    if response.status_code != 200:
        raise FacebookApiError(
            f"Facebook trả HTTP {response.status_code} khi lấy token "
            "(request bị chặn, không phải do cookie)."
        )

    html = response.text

    # Facebook ghi ACCOUNT_ID = 0 khi phiên chưa đăng nhập — dấu hiệu chắc chắn
    # để phân biệt cookie chết với việc đổi cấu trúc trang.
    account = re.search(r'"(?:ACCOUNT_ID|USER_ID)":"(\d+)"', html)
    if account and account.group(1) == "0":
        raise FacebookApiError(
            "Cookie đã hết hạn, bị đăng xuất hoặc đang checkpoint "
            "(Facebook trả về trạng thái chưa đăng nhập)."
        )

    fb_dtsg = _first_match(html, _DTSG_PATTERNS)
    if not fb_dtsg:
        raise FacebookApiError("Không lấy được fb_dtsg — cookie đã chết hoặc bị checkpoint.")

    lsd = _first_match(html, (r'\["LSD",\[\],\{"token":"(.*?)"',))
    if not lsd:
        raise FacebookApiError("Không lấy được lsd — cookie đã chết hoặc bị checkpoint.")

    return {
        "fb_dtsg": fb_dtsg,
        "lsd": lsd,
        "jazoest": _compute_jazoest(fb_dtsg),
        "user_id": extract_c_user(cookie_string),
    }


# --------------------------------------------------------------------------- #
# Đọc dữ liệu
# --------------------------------------------------------------------------- #

def get_list_business_manager(cookies: str, info_token: dict) -> dict[str, str]:
    """Danh sách Business Manager của cookie.

    Returns:
        ``{bm_id: bm_name}`` — vd ``{'1424281276385197': 'DT 1001 pages'}``.
    """
    friendly = "NorthStarBusinessUnifiedScopingSelectorPopoverContainerAllFirstLevelScopesQuery"
    payload = _base_payload(
        extract_b_user(cookies),
        info_token,
        friendly,
        {
            "businessToolName": "MBS_SETTING",
            "contextUri": f"{BASE_URL}/latest/settings/business_users",
            "countLimit": 1000,
            "filterParams": {
                "business_tool_name": "MBS_SETTING",
                "should_check_inbox_onboarding": True,
            },
            "firstLevelScopeId": "1",
            "searchInput": "",
            "zeroLevelScopeId": None,
            "fetchNumberForBusinessScopes": 1000,
            "shouldEnableYAUsabilityImprovement": False,
        },
        DOC_IDS["list_bm"],
        extra={"__req": "e"},
    )

    data = _post(cookies, payload, _headers(cookies, friendly, info_token["lsd"]))
    try:
        edges = data["data"]["viewer"]["meta_business_scoping"]["business_scopes"]["edges"]
    except (KeyError, TypeError) as exc:
        raise FacebookApiError("Không đọc được danh sách BM từ phản hồi.") from exc

    return {edge["node"]["scope_id"]: edge["node"]["scope_name"] for edge in edges}


def get_list_group_bm(
    cookies: str,
    info_token: dict,
    bm_id: str,
    on_progress: Callable[[int], None] | None = None,
) -> list[dict]:
    """Danh sách nhóm tài sản (Business Asset Group) của một BM.

    Returns:
        list ``{'id': ..., 'name': ...}``.
    """
    friendly = "BizKitSettingsBusinessAssetsListContainerQuery"
    headers = _headers(
        cookies,
        friendly,
        info_token["lsd"],
        referer=f"{BASE_URL}/latest/settings/business_asset_groups?business_id={bm_id}",
    )

    groups: list[dict] = []
    cursor = ""
    while True:
        payload = _base_payload(
            extract_c_user(cookies),
            info_token,
            friendly,
            {
                "businessID": bm_id,
                "assetTypes": ["BUSINESS_RESOURCE_GROUP"],
                "searchTerm": None,
                "orderBy": None,
                "assetFilters": {
                    "whatsapp_business_account_statuses": ["ACTIVE", "ONBOARDING"],
                    "exclude_catalog_segments": None,
                },
                "globalFilters": {},
                "includeDiscoveryAssets": False,
                "shouldSkip": False,
                "count": PAGE_SIZE,
                "cursor": cursor,
            },
            DOC_IDS["list_group"],
            extra={"__bid": bm_id, "__req": "6e"},
        )

        data = _post(cookies, payload, headers)
        try:
            connected = data["data"]["business"]["connected_objects"]
        except (KeyError, TypeError) as exc:
            raise FacebookApiError("Không đọc được danh sách nhóm từ phản hồi.") from exc

        for edge in connected.get("edges", []):
            group_id = str(_deep_find(edge.get("node", {}), "id") or "")
            if group_id:
                groups.append({"id": group_id, "name": _asset_name(edge, group_id)})

        if on_progress:
            on_progress(len(groups))

        page_info = connected.get("page_info") or {}
        if not page_info.get("has_next_page"):
            break
        cursor = page_info.get("end_cursor") or ""
        if not cursor:
            break

    return groups


def get_list_fanpage_bm(
    cookies: str,
    info_token: dict,
    bm_id: str,
    on_progress: Callable[[int], None] | None = None,
) -> list[dict]:
    """Toàn bộ Fanpage thuộc một BM (tự phân trang).

    Returns:
        list ``{'id': ..., 'name': ...}``.
    """
    friendly = "BizKitSettingsBusinessAssetsListPaginationQuery"
    headers = _headers(
        cookies,
        friendly,
        info_token["lsd"],
        referer=f"{BASE_URL}/latest/settings/pages?business_id={bm_id}",
    )

    pages: list[dict] = []
    seen: set[str] = set()
    cursor = ""
    while True:
        payload = _base_payload(
            extract_c_user(cookies),
            info_token,
            friendly,
            {
                "assetFilters": None,
                "assetTypes": ["PAGE"],
                "businessID": bm_id,
                "count": PAGE_SIZE,
                "cursor": cursor,
                "globalFilters": None,
                "includeDiscoveryAssets": False,
                "orderBy": None,
                "searchTerm": None,
                "id": bm_id,
            },
            DOC_IDS["list_page"],
            extra={"__req": "ih"},
        )

        data = _post(cookies, payload, headers)
        try:
            connected = data["data"]["node"]["connected_objects"]
        except (KeyError, TypeError) as exc:
            raise FacebookApiError("Không đọc được danh sách page từ phản hồi.") from exc

        for edge in connected.get("edges", []):
            page_id = str((edge.get("node") or {}).get("id") or "")
            if page_id and page_id not in seen:
                seen.add(page_id)
                pages.append({"id": page_id, "name": _asset_name(edge, page_id)})

        if on_progress:
            on_progress(len(pages))

        page_info = connected.get("page_info") or {}
        if not page_info.get("has_next_page"):
            break
        cursor = page_info.get("end_cursor") or ""
        if not cursor:
            break

    return pages


# --------------------------------------------------------------------------- #
# Ghi dữ liệu
# --------------------------------------------------------------------------- #

def create_group_bm(cookies: str, info_token: dict, bm_id: str, group_name: str) -> str:
    """Tạo một nhóm tài sản mới trong BM.

    Returns:
        ID của nhóm vừa tạo.
    """
    friendly = "BizKitSettingsCreateBAGMutation"
    payload = _base_payload(
        extract_c_user(cookies),
        info_token,
        friendly,
        {"business_id": bm_id, "bag_name": group_name},
        DOC_IDS["create_group"],
        extra={"__crn": "comet.bizweb.BusinessCometBizSuiteSettingsBusinessAssetGroupsRoute"},
    )

    headers = _headers(
        cookies,
        friendly,
        info_token["lsd"],
        referer=f"{BASE_URL}/latest/settings/business_asset_groups?business_id={bm_id}",
    )

    data = _post(cookies, payload, headers)
    group_id = _deep_find(data.get("data", {}), "id")
    if not group_id:
        raise FacebookApiError(f"Tạo nhóm '{group_name}' thất bại: không nhận được ID nhóm.")
    return str(group_id)


def share_page_to_group_bm(
    cookies: str,
    info_token: dict,
    bm_id: str,
    group_bm_id: str,
    list_page_id: str | Sequence[Any],
    batch_size: int = 50,
    on_batch: Callable[[int, int], None] | None = None,
) -> int:
    """Thêm page vào nhóm tài sản; tự chia lô để tránh payload quá lớn.

    Args:
        list_page_id: chuỗi (mỗi dòng một ID) hoặc list ID.
        batch_size: số page tối đa mỗi request.
        on_batch: callback ``(số_page_đã_xong, tổng_số_page)`` sau mỗi lô.

    Returns:
        Số page đã gửi thành công.
    """
    page_ids = parse_page_ids(list_page_id)
    if not page_ids:
        return 0

    friendly = "BizKitSettingsBusinessAssetGroupAddAssetsMutation"
    headers = _headers(
        cookies,
        friendly,
        info_token["lsd"],
        referer=(
            f"{BASE_URL}/latest/settings/business_asset_groups/?business_id={bm_id}"
            f"&selected_asset_id={group_bm_id}&selected_asset_type=business-resource-group"
        ),
    )

    done = 0
    for start in range(0, len(page_ids), max(1, batch_size)):
        batch = page_ids[start : start + max(1, batch_size)]
        payload = _base_payload(
            extract_c_user(cookies),
            info_token,
            friendly,
            {
                "businessID": bm_id,
                "bagID": group_bm_id,
                "assets": [{"asset_ids": batch, "asset_type": "PAGE"}],
                "scopedUserOrRequestIDs": None,
                "assetPermissions": None,
            },
            DOC_IDS["add_assets"],
            extra={
                "__bid": bm_id,
                "__req": "20",
                "__crn": "comet.bizweb.BusinessCometBizSuiteSettingsBusinessAssetGroupsRoute",
            },
        )
        _post(cookies, payload, headers)
        done += len(batch)
        if on_batch:
            on_batch(done, len(page_ids))

    return done


def remove_group_bm(cookies: str, info_token: dict, bm_id: str, group_bm_id: str) -> bool:
    """Xoá một nhóm tài sản khỏi BM."""
    friendly = "BizKitSettingsRemoveBusinessAssetGroupMutation"
    payload = _base_payload(
        extract_c_user(cookies),
        info_token,
        friendly,
        {"bagID": group_bm_id, "businessID": bm_id},
        DOC_IDS["remove_group"],
        extra={
            "__bid": bm_id,
            "__crn": "comet.bizweb.BusinessCometBizSuiteSettingsBusinessAssetGroupsRoute",
        },
    )

    headers = _headers(
        cookies,
        friendly,
        info_token["lsd"],
        referer=(
            f"{BASE_URL}/latest/settings/business_asset_groups/?business_id={bm_id}"
            f"&selected_asset_id={group_bm_id}&selected_asset_type=business-resource-group"
        ),
    )

    _post(cookies, payload, headers)
    return True


# --------------------------------------------------------------------------- #
# BM đối tác (Partner)
# --------------------------------------------------------------------------- #

def get_list_partner_bm(cookies: str, info_token: dict, bm_id: str) -> list[dict]:
    """Danh sách BM đối tác của một BM gốc.

    Returns:
        list ``{'id': ..., 'name': ...}``.
    """
    friendly = "BusinessCometBizSuiteSettingsPartnersRootQuery"
    payload = _base_payload(
        extract_c_user(cookies),
        info_token,
        friendly,
        {"businessID": bm_id, "isUnifiedSettingsV2": True},
        DOC_IDS["list_partner"],
        extra={
            "__bid": bm_id,
            "__req": "4i",
            "__crn": "comet.bizweb.BusinessCometBizSuiteSettingsBusinessUsersRoute",
        },
    )

    headers = _headers(
        cookies,
        friendly,
        info_token["lsd"],
        referer=f"{BASE_URL}/latest/settings/partners?business_id={bm_id}",
    )

    data = _post(cookies, payload, headers)
    # Tìm theo tên connection thay vì đường dẫn cứng data.business.all_partners_
    # businesses — phản hồi còn kèm 'id' của chính BM gốc ở cùng cấp.
    connection = _deep_find(data.get("data") or {}, "all_partners_businesses")
    if not isinstance(connection, dict):
        raise FacebookApiError("Không đọc được danh sách đối tác từ phản hồi.")

    partners: list[dict] = []
    seen: set[str] = set()
    for edge in connection.get("edges") or []:
        node = (edge or {}).get("node") or {}
        partner_id = str(node.get("id") or "")
        # BM gốc không phải đối tác của chính nó — loại cho chắc.
        if partner_id and partner_id != bm_id and partner_id not in seen:
            seen.add(partner_id)
            partners.append({"id": partner_id, "name": node.get("name") or partner_id})

    return partners


def share_page_partner_bm(
    cookies: str,
    info_token: dict,
    bm_id: str,
    partner_bm_id: str,
    list_page_id: str | Sequence[Any],
    batch_size: int = 50,
    on_batch: Callable[[int, int], None] | None = None,
) -> int:
    """Chia page của BM gốc sang một BM đối tác; tự chia lô như khi chia vào nhóm.

    Args:
        list_page_id: chuỗi (mỗi dòng một ID) hoặc list ID.
        batch_size: số page tối đa mỗi request.
        on_batch: callback ``(số_page_đã_xong, tổng_số_page)`` sau mỗi lô.

    Returns:
        Số page đã gửi thành công.
    """
    page_ids = parse_page_ids(list_page_id)
    if not page_ids:
        return 0

    friendly = "useBulkAssignAssetsToPartnersMutation"
    headers = _headers(
        cookies,
        friendly,
        info_token["lsd"],
        referer=f"{BASE_URL}/latest/settings/partners?business_id={bm_id}",
    )

    done = 0
    for start in range(0, len(page_ids), max(1, batch_size)):
        batch = page_ids[start : start + max(1, batch_size)]
        payload = _base_payload(
            extract_c_user(cookies),
            info_token,
            friendly,
            {
                "businessID": bm_id,
                "surfaceParams": {
                    "flow_source": "BIZ_WEB",
                    "entry_point": "BIZWEB_SETTINGS_PARTNERS_TAB",
                    "tab": "PARTNERS",
                },
                "toBusinessID": partner_bm_id,
                "assetAssignments": [
                    {
                        "asset_ids": batch,
                        "asset_type": "PAGE",
                        "permitted_task_ids": PARTNER_PAGE_TASKS,
                    }
                ],
                "qplJoinID": "f91662c34a24b039d",
            },
            DOC_IDS["share_partner"],
            extra={
                "__bid": bm_id,
                "__req": "1d",
                "__crn": "comet.bizweb.BusinessCometBizSuiteSettingsBMPartnersRoute",
                "qpl_active_flow_ids": "608576956",
            },
        )
        _post(cookies, payload, headers)
        done += len(batch)
        if on_batch:
            on_batch(done, len(page_ids))

    return done


def remove_partner_bm(cookies: str, info_token: dict, bm_id: str, partner_bm_id: str) -> bool:
    """Gỡ một BM đối tác khỏi BM gốc."""
    friendly = "BizKitSettingsRemoveBusinessPartnerMutation"
    payload = _base_payload(
        extract_c_user(cookies),
        info_token,
        friendly,
        {"businessID": bm_id, "partnerBusinessID": partner_bm_id},
        DOC_IDS["remove_partner"],
        extra={
            "__bid": bm_id,
            "__req": "3e",
            "__crn": "comet.bizweb.BusinessCometBizSuiteSettingsBMPartnersRoute",
        },
    )

    headers = _headers(
        cookies,
        friendly,
        info_token["lsd"],
        referer=(
            f"{BASE_URL}/latest/settings/partners?business_id={bm_id}"
            f"&selected_partner_id={partner_bm_id}"
        ),
    )

    _post(cookies, payload, headers)
    return True
