# 곡소리샘 — 한국주식 곡소리 판독기

종토방(네이버 증권 종목토론방) 분위기와 실제 주가 낙폭을 겹쳐서 오늘 시장의 "곡소리"를 0~100으로 보여 주는 웹사이트입니다.

- 라이브: https://jeonghyunseok.github.io/goksorisam/
- 서버·DB 없음. 정적 파일 + GitHub Pages + GitHub Actions 만 씁니다.

## 구성

```
index.html                화면 (오늘 / 랭킹 / 판독기)
assets/style.css          스타일
assets/app.js             화면 로직 + 붙여넣기 판독기
data/goksori.json         오늘 데이터 (Actions 가 자동 갱신)
data/keywords.json        공포·희망·해탈 키워드 사전 (수집기와 화면이 함께 씀)
scripts/fetch_goksori.py  데이터 수집기 (표준 라이브러리만 사용)
docs/github-actions-update-goksori.yml   장중 자동 갱신 워크플로 (아래 '자동 갱신 켜기' 참고)
```

## 자동 갱신 켜기 (한 번만)

Pickle의 GitHub 연동에는 워크플로 파일을 쓸 권한이 없어서, 이 파일만은 GitHub 화면에서 한 번 넣어야 합니다.

1. https://github.com/jeonghyunseok/goksorisam/new/main/.github/workflows 접속
2. 파일 이름: `update-goksori.yml`
3. `docs/github-actions-update-goksori.yml` 내용을 그대로 붙여넣고 Commit

실행 시각은 평일 08:40, 장중 15분 간격(09:00~15:45), 16:10 KST입니다. 실패하면 기존 데이터를 그대로 두고 경고만 남깁니다.

## 점수 계산

1. **종목 곡소리 점수** = 등락률 점수 45% + 종토방 글 분위기 점수 55%
   - 등락률 점수 = `50 - 8 × 등락률(±6%로 자름)` → 많이 빠질수록 높음
   - 글 분위기 점수 = 공포 단어 + 0.6 × 해탈 단어 대비 희망 단어 비율 (표본이 적으면 50 쪽으로 당김)
2. **시장 곡소리 지수** = 종목별 점수의 단순 평균 (20종목 동일 가중)
3. 구간: 0~24 평온 / 25~44 술렁 / 45~64 비명 / 65~84 패닉 / 85~100 바닥 시그널

## 데이터 출처

- 시세: Yahoo Finance chart API (일봉 종가로 전일 종가를 계산)
- 종토방: 네이버 증권 종목토론방 공개 목록 API (`stock.naver.com/api/community/discussion/posts`)
- 요청은 1종목씩 순차 처리하고 사이에 0.6~1.1초 대기를 둡니다. 실패한 종목은 이전 값을 유지하고, 글을 못 읽으면 등락률만으로 점수를 냅니다.

## 로컬 실행

```bash
python3 scripts/fetch_goksori.py --delay 0.5   # data/goksori.json 갱신
python3 -m http.server 8000                    # http://localhost:8000
```

## 참고

이 지표는 커뮤니티 심리 참고용입니다. 투자 권유가 아니며, 투자 판단과 책임은 사용자에게 있습니다. 광고·후원·결제 요소는 넣지 않았습니다.
