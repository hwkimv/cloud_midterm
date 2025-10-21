FROM python:3.11

WORKDIR /app

COPY api/requirements.txt /app/requirements.txt
# PyPI 안 쓰고 APT로 Flask 설치 (시스템 파이썬 경로)
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-flask ca-certificates && \
    rm -rf /var/lib/apt/lists/*


COPY api/ /app/

# Flask가 리슨하는 포트를 노출하세요 (예: 5000)
EXPOSE 5000

# 컨테이너 시작 시 Flask 앱을 실행하도록 CMD를 작성하세요
# ✅ 시스템 파이썬으로 실행 (APT로 설치된 Flask 사용)
CMD ["/usr/bin/python3", "app.py"]