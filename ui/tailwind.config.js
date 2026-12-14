/** carpick-rag Tailwind 설정 — Streamlit 위에 얹으므로 preflight(전역 리셋)는 끄고, ui/*.py 의 클래스만 생성한다.
 *  빌드: npm run build:css  →  ui/tailwind.css (커밋 대상, Streamlit Cloud 에는 Node 가 필요 없다)
 *  important: "#root" — 유틸리티 앞에 #root 를 붙여 Streamlit 마크다운 기본 스타일(p·h4 여백 등)보다 우선하게 한다.
 *  주의: 클래스 이름은 파이썬 문자열에 '완전한 형태'로 써야 스캔된다(f"bg-{tone}" 금지 — cr_components.TONE 같은 맵을 쓸 것).
 *        space-x/space-y/divide 유틸리티는 쓰지 않는다 — 결과 CSS 에 꺾쇠(>)가 생겨 st.html 이 style 을 지운다. */
module.exports = {
  content: ["./ui/**/*.py"],
  important: "#root",
  corePlugins: { preflight: false, container: false },
  theme: {
    extend: {
      colors: {
        ink: { DEFAULT: "#0F141A", 2: "#2B3442" },
        sub: "#5B6577",
        muted: "#94A0B4",
        line: "#E4E7EC",
        paper: "#F4F5F7",
        cloud: "#EDF0F3",
        asphalt: { DEFAULT: "#11161D", 2: "#19202A", 3: "#252E3A" },
        hazard: { DEFAULT: "#FFC72C", dark: "#D99E00", soft: "#FFF5D6", deep: "#6B4D00" },
        hwy: { DEFAULT: "#0B6B46", dark: "#07502F", soft: "#E2F2EA", bright: "#12A36A" },
        cobalt: { DEFAULT: "#2E6BD9", dark: "#1849A9", soft: "#EAF1FD" },
        flare: { DEFAULT: "#F06A1D", dark: "#B4470A", soft: "#FFF0E6" },
        stop: { DEFAULT: "#D7262E", dark: "#A81920", soft: "#FDECEC" },
        grape: { DEFAULT: "#7A5AF8", dark: "#5925DC", soft: "#F0ECFE" },
      },
      fontFamily: {
        sans: ['"SUIT Variable"', '"Pretendard Variable"', "-apple-system", "system-ui", '"Malgun Gothic"', "sans-serif"],
        display: ['"Black Han Sans"', '"SUIT Variable"', "sans-serif"],
        num: ['"Rajdhani"', '"SUIT Variable"', "sans-serif"],
        mono: ['"JetBrains Mono"', "ui-monospace", "Consolas", "monospace"],
      },
      boxShadow: {
        soft: "0 1px 2px rgba(15,20,26,.04), 0 4px 16px rgba(15,20,26,.06)",
        lift: "0 26px 50px -22px rgba(15,20,26,.45)",
        hazard: "0 14px 32px -14px rgba(217,158,0,.7)",
      },
      maxWidth: { site: "1240px" },
    },
  },
};
