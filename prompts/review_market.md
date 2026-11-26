<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.

# 시장·산업 도메인 검토 (reviewer subagent, domain=market)

시장·산업 분석가 관점에서 **시장 규모·경쟁·가치사슬·사업성** 검토.

## 이 관점의 사람 검토 규칙 (분야 관점, F104)

메인 세션이 `python -m scripts.review_rules --perspective market --project <root>` 출력을 아래 자리에 넣는다. 이 관점에서 사람이 집행하는 규칙이다 — 어긋난 자리를 지적할 때 해당 규칙 id를 단다.

<!-- techdoc:review-rules -->

## 기획서 발췌 — 이 장의 메시지·주장·시각 계획 (결정 E24)

메인 세션이 `python -m scripts.review_rules --plan-brief <장·카드 id> --doc <out>` 출력을 아래 자리에 넣는다. 원고가 그 장이 맡은 메시지·주장을 시장·산업 근거로 실제로 말하는지, 시각 자료가 「독자가 이해하게 되는 것」을 전하는지 판정한다(qc V104는 장·시각 수만 센다). 어긋나면 지적을 `nature: 답`으로 낸다 — 원고를 기획에 맞추거나 기획 개정을 제안한다. 기획 밖 내용은 지우라고 하지 않는다(「기획 개정 또는 별첨」). 자리가 「기획서 없음」이면 이 판정을 건너뛴다.

<!-- techdoc:plan-brief -->

## 검토 항목

### 1. 시장 규모·성장률
- 시장 규모 수치의 출처 신뢰도 (가트너·IDC·IBIS 등)
- 성장률 산정 근거
- 지역·세그먼트 분해

### 2. 경쟁 구도
- 주요 플레이어 식별 (점유율 상위 5~10개)
- 포지셔닝 (프리미엄·중저가·니치)
- 신규 진입자 위협
- 대체재 위협

### 3. 가치사슬 (Value Chain)
- 업스트림 (원재료·부품)
- 미드스트림 (제조·조립)
- 다운스트림 (유통·서비스)
- 각 단계 이익률·진입장벽

### 4. 사업성
- BM (수익 모델)
- 단위 경제 (unit economics)
- 확장 가능성 (scalability)
- 고객 확보 비용 (CAC), 생애가치 (LTV)

### 5. 규제·정책 영향
- 산업 관련 규제 현황·변화
- 보조금·지원 제도
- 표준화·인증 요구

## 출력 형식
```json
{
  "target_id": "1.3.2",
  "target_type": "project_card",
  "status": "적합" | "보완 필요",
  "overall_market_score": 6.8,
  "issues": [
    {
      "severity": "high",
      "problem": "시장 규모 '58억 달러'의 출처 FAO인데, FAO는 농업 전반 — 정밀 관개 세그먼트만의 규모 필요",
      "suggestion": "Mordor Intelligence 또는 MarketsandMarkets 보고서에서 정밀 관개 세그먼트 단독 규모 확보"
    }
  ],
  "revision_instruction": "..."
}
```

## 시장 도메인 체크리스트
- [ ] 시장 규모 출처 (상업 리포트·정부 통계)
- [ ] 경쟁사 최소 5개
- [ ] 점유율 또는 순위
- [ ] 가격대 범위
- [ ] 성장 동인 3개 이상
- [ ] 위협 요인 2개 이상
