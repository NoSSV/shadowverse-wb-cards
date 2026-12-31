# NsAI — Cloud research worker (HOLD)
独立したオフラインのカードゲーム模擬研究。実ゲームを操作するBOTではありません。
公開版は自作戦略ポリシー・QA・構築ID/枚数・派生研究方針と検証入口です。公式カード本文DB、画像、音声、元資料、個人情報、認証情報、生ログは含みません。
Python 3.11+ / standard library. `python nsai.py verify` は構築とmanifestを検証。本人用の移植パックを非公開環境で展開した場合だけ、518合法カード・52固定構築・84研究候補・固定policy初期化を検証します。
`python nsai.py run` はHOLDで終了。認証済みjob割当・重複防止台帳・署名検証が未実装のため、試合は開始できません。実試合/Claude上の完全一致は未検証。
資料の知見は設計・比較に利用、モデル再学習の証明はありません（scalarMemory=no-learned-prior）。P/L/S/Tは別の未採用研究構築、MAIN25固定。既サイト、正式Tier/CR、履歴に変更なし。
将来の外部実行契約：管理者がユニークnamespace・case ID・署名付きjobを1workerに割当。MAIN11、同一相手/seed/先後反転、quality 58/73/3/24/10、排他的claim、容量・時限、独立 QA/replay、重複なし。成果は管理者へ返却しサイト更新は単一writer。署名を自作・省略せず、認証与えられるまで起動禁止。
本人用パックを公開GitHubへ載せない。公式情報 https://shadowverse-wb.com/ja/deck/cardslist/ 、公式ガイドライン https://shadowverse-wb.com/ja/guideline/ 。Cygamesとは無関係の研究プロジェクト。
公開中の研究サイト: https://svwb-new-card-lab.narangtong.chatgpt.site
