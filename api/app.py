# Flask 기반 간단 가계부 API
# ------------------------------------------------------------
# 기능 요약
# - 데이터 파일: /app/data/expenses.json  (초기: [])
# - GET  /api/records   : 저장된 모든 지출 데이터(JSON 배열) 반환
# - POST /api/records   : {title, amount, date} 유효성 검사 후 저장
# - GET  /api/summary   : {count, total} 형식으로 건수/총합 반환
# - GET  /api/download  : 원본 expenses.json 파일 다운로드
#
# 운영 팁
# - 본 예시는 파일(JSON)을 간단한 영속 저장소로 사용합니다.
# - 동시 쓰기 상황(멀티 프로세스/스레드)에서는 파일 경합 문제가 있을 수 있으니
#   실제 운영에서는 DB(SQLite, Postgres 등) 또는 파일 잠금 처리 고려가 필요합니다.
# ------------------------------------------------------------

from flask import Flask, jsonify  # jsonify는 JSON 응답(Response)을 쉽게 만들어 줌
from pathlib import Path
import json, re

app = Flask(__name__)

# ------------------------------------------------------------
# 데이터 파일 경로 준비
# - /app/data/expenses.json 파일이 없으면 "[]"로 초기화
# - Docker 컨테이너 환경(/app 경로)에서 쓰기 권한을 가정
# ------------------------------------------------------------
DATA_PATH = Path("/app/data/expenses.json")
DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
if not DATA_PATH.exists():
    # 파일이 없으면 빈 리스트로 초기화하여 JSON 파싱 에러 방지
    DATA_PATH.write_text("[]", encoding="utf-8")

# ------------------------------------------------------------
# 날짜 정규표현식: YYYY-MM-DD
# - 2025-10-21 과 같은 4-2-2 자리수 형식만 통과
# - 윤년 검사/월-일 범위 검사는 단순화를 위해 생략(필요 시 datetime.strptime 사용)
# ------------------------------------------------------------
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# ------------------------------------------------------------
# 내부 유틸 함수: 데이터 로드/저장
# - 파일이 손상되었거나 파싱에 실패하면 안전하게 빈 배열로 리셋
# - 저장 시 ensure_ascii=False 로 한글 깨짐 방지, indent=2 로 가독성 향상
# ------------------------------------------------------------
def _load():
    """expenses.json 내용을 파싱하여 리스트 반환(에러 시 빈 리스트로 복구)."""
    try:
        return json.loads(DATA_PATH.read_text(encoding="utf-8"))
    except Exception:
        # 파일 손상/깨짐 등 예외 발생 시 파일을 재생성하여 서비스 계속 가능하게 함
        DATA_PATH.write_text("[]", encoding="utf-8")
        return []

def _save(items):
    """리스트를 JSON 문자열로 변환하여 expenses.json에 저장."""
    DATA_PATH.write_text(
        json.dumps(items, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

# ============================================================
# ① GET /api/records : 저장된 지출 데이터 전체 조회
#    - 응답: JSON 배열
#    - 예: [{"title":"커피","amount":4500.0,"date":"2025-10-21"}, ...]
# ============================================================
@app.get("/api/records")
def get_records():
    """누적 지출 기록 목록 반환"""
    # Flask의 jsonify는 Content-Type: application/json 헤더를 자동 설정
    return jsonify(_load())

# ============================================================
# ② POST /api/records : 새 지출 데이터 추가
#    - 본문(JSON): { "title": str, "amount": number|str, "date": "YYYY-MM-DD" }
#    - 유효성 검사:
#        * title: 공백 제거 후 비어있으면 400
#        * amount: float 변환 실패 또는 음수면 400
#        * date: 정규표현식 불일치면 400
#    - 성공 시: 201 Created, {"message": "..."} 반환
#    - 실패 시: 400 Bad Request, {"error": "..."} 반환
# ============================================================
@app.post("/api/records")
def add_record():
    """지출 기록 추가: {title, amount, date}"""
    from flask import request  # 지연 임포트(테스트/다른 모듈 유연성 위해)
    # request.get_json(silent=True) :
    # - 본문이 JSON이 아니어도 예외를 발생시키지 않고 None 반환
    #   → or {} 로 방어적 할당
    data = request.get_json(silent=True) or {}

    # 각 필드 추출 및 전처리
    title = (data.get("title") or "").strip()  # 공백만 있는 입력 방지
    amount = data.get("amount")
    date = (data.get("date") or "").strip()

    # ---------- 유효성 검사 ----------
    # 1) 제목 필수
    if not title:
        return jsonify({"error": "지출 항목 이름(title)을 입력하세요."}), 400

    # 2) 금액 숫자 변환
    #    - "4500" 같은 문자열도 float으로 변환 허용
    #    - None, "오천원" 등은 변환 실패 → 400
    try:
        amount = float(amount)
    except Exception:
        return jsonify({"error": "금액(amount)은 숫자여야 합니다."}), 400

    # 3) 금액 음수 불가(0원 이상 허용)
    if amount < 0:
        return jsonify({"error": "금액은 0 이상이어야 합니다."}), 400

    # 4) 날짜 형식 검사(YYYY-MM-DD)
    #    - 더 엄격한 검증(존재하는 날짜인지)은 datetime.strptime로 확장 가능
    if not DATE_RE.match(date):
        return jsonify({"error": "날짜 형식이 올바르지 않습니다. (예: 2025-10-21)"}), 400

    # ---------- 저장 처리 ----------
    # 파일에서 기존 항목 로드 → 새 레코드 추가 → 파일에 저장
    items = _load()
    items.append({"title": title, "amount": amount, "date": date})
    _save(items)

    # 201 Created: 생성 성공을 나타내는 REST 관례 준수
    return jsonify({"message": "지출 내역이 추가되었습니다."}), 201

# ============================================================
# ③ GET /api/summary : 요약 정보 반환
#    - 응답: {"count": <총 건수>, "total": <금액 합계>}
#    - total은 float 합계(소수 포함). 정수만 원한다면 int 캐스팅 고려.
# ============================================================
@app.get("/api/summary")
def summary():
    """전체 건수와 총합 반환"""
    items = _load()
    # float()로 한 번 더 감싸 방어적 합산(혹시라도 amount가 문자열로 저장되어 있을 때)
    total = sum(float(x.get("amount", 0)) for x in items)
    return jsonify({"count": len(items), "total": total})

# ============================================================
# ④ GET /api/download : 원본 expenses.json 파일 다운로드
#    - 브라우저에서 파일 다운로드 대화상자 뜨도록 as_attachment=True
#    - download_name으로 파일명 지정
#    - mimetype을 application/json으로 명시
#    - max_age=0 : 캐싱 방지(항상 최신 파일 받도록)
# ============================================================
@app.get("/api/download")
def download_json():
    """expenses.json 파일 다운로드"""
    from flask import send_file  # 파일 응답 유틸
    return send_file(
        DATA_PATH,
        mimetype="application/json",
        as_attachment=True,
        download_name="expenses.json",
        max_age=0,  # 캐시 무효화(프록시/브라우저가 항상 최신 파일 수신)
    )

# ------------------------------------------------------------
# 헬스체크 엔드포인트(옵션)
# - 컨테이너 오케스트레이션(k8s, Docker) 환경에서 상태 확인용
# ------------------------------------------------------------
@app.get("/healthz")
def healthz():
    return "ok", 200

# ------------------------------------------------------------
# 로컬 실행 엔트리포인트
# - 컨테이너에서 실행 시에는 보통 gunicorn/uwsgi 등을 권장
# - 개발 로컬 테스트에서는 아래 실행 방법 사용
# ------------------------------------------------------------
if __name__ == "__main__":
    # 모든 인터페이스에서 수신(컨테이너/다른 장치 접근 허용), 포트는 5000
    app.run(host="0.0.0.0", port=5000)
