# 兒童 OT 診所預約及候補系統

> 本文保留最初嘅訪談問題、原型假設及驗收目標。現有功能及里程碑進度請參閱 [README](README.md)。以下預約及補位 API 屬設計草案，實作時沿用 /api/v1/ 前綴。

## 第一輪訪談

請 OT 用虛構例子示範一次取消到補位，記低「現時步驟、例外、希望改善、驗收條件」。先問以下問題。

- 60 分鐘係見面時間定已包含整理房間、寫紀錄？邊啲情況要預留空檔？
- 同一家庭有兩名小朋友，邊位聯絡人負責邊個預約？聯絡人可否按小朋友而不同？
- 候補要考慮地點、指定 OT、所需時長、最短通知時間嗎？同時符合時點排先後？
- 聯絡第一位家長後會唔會留位？幾耐後可聯絡下一位？無回覆同拒絕一次分別點處理？
- 接受單次補位後，仲需唔需要排長期固定時段？

以下係原型假設，未經 OT 驗收。單一地點 S1、治療室 R1、OT1。排期按 Sydney 當地時間。候補只處理一次性預約，聯絡期間唔鎖位，成功先移出候補。唔處理真實資料、付款、醫療報告或自動發訊息。

## 資料與驗收

執行 python generate.py 會覆寫同目錄 clinic.json。純虛構，無需外部 API。固定示範時間為 2027-05-05 星期三中午 Sydney 時間，週一開始計。程式只為五月樣本使用固定 +10 時差，正式排程用 Australia/Sydney 時區轉換，資料庫保存 UTC。Demo 畫面以 as_of 為準，避免用電腦今日日期令畫面空白。

- 40 名兒童、40 名聯絡人、41 條關係。C01 和 C02 共用 G01，C01 另有 G41。主要聯絡人設定放關係表。
- 本週 30 筆預約，12 Completed、16 Confirmed、1 Cancelled、1 NoShow。今日 6 筆，其中 4 筆為 Confirmed。A15 於中午結束，12:00 後未開始嘅只有 A16、A17、A18 共 3 筆。候補 9 Waiting、1 Paused。
- 取消 A18，保留原紀錄，星期三 16–17 時空出。按同地點、Waiting、星期、完整時段、服務長度及無其他衝突篩選，按查詢日期及 ID 排序。預期 C31、C32、C40。C33 暫停，C34 最遲 16 時離開。
- C31 拒絕今次但保留候補，C32 接受。新增預約，標記 C32 候補為 Booked，分配 OT1，轉為 Active。此時本週共 31 筆、取消 2 筆、16 Confirmed、Waiting 8、Active 31。取消紀錄仍可追查。
- 同時兩位前台嘗試補同一時段，只可以一位成功。第二位收到 409 並重新載入，失敗交易唔可以改變候補狀態或留下成功紀錄。

## 開發清單

| 日 | 實作 | 驗收 |
|---|---|---|
| 1 | 訪談、三頁草圖、Django + PostgreSQL + React 工程 | OT 能指出流程遺漏 |
| 2 | Client、Guardian、ClientGuardian、Therapist、Room、Appointment、WaitlistEntry 及 seed_demo 指令 | 重跑按穩定 ID 匯入，無重複，核對樣本數字 |
| 3 | Django Session、CSRF、Groups、API 權限 | 前台管理預約，OT 只見已分配個案，Owner 管理帳戶及查操作日誌。使用額外測試 OT2 驗證不可跨人員查看 |
| 4–5 | DRF 預約 API、日程清單、改期及取消、AuditEvent | 重疊被拒、相鄰可約、取消後可重用、改期失敗保留原時段 |
| 6 | 候補建議、ContactAttempt、補位交易 | 跑通 A18 情境及並發測試 |
| 7–8 | React 日程、家庭聯絡頁、候補側欄、統計卡 | 用兩種角色完成 UAT，記錄實際意見及修改 |
| 9–10 | pytest、Vitest、Docker Compose、GitHub Actions、示範影片或截圖 | 新環境按 README 重建，CI 跑通測試及 build |

開發期每個功能同步寫測試。時間不足優先完成 A18，延後獨立 Dashboard、拖放月曆、循環預約及雲端部署。

## 實作細節

- GET /api/appointments/?date=2027-05-05，POST /api/appointments/{id}/cancel/，GET /api/appointments/{id}/matches/，POST /api/waitlist/{id}/contacts/，POST /api/appointments/{id}/backfill/。取消與補位獨立提交，補位失敗仍然保留取消。
- Appointment 用 [start,end) 半開區間，end 必須晚於 start。PostgreSQL 分別為 OT、房間、小朋友設定有效預約時段排斥約束，Cancelled 不佔位。用不同開始時間但部分重疊嘅例子測試。
- 補位交易鎖定候補及原單，重查狀態和時段，新增預約並關聯原單，更新候補及個案，寫操作事件後一併提交。只記操作人、時間、物件 ID 及必要狀態變動。
- Dashboard 先顯示今日餘下預約、Waiting、已完成時數、本週取消筆數。已完成時數按實際完成預約長度相加，唔推算已收款。使用率需另建可預約工時表。
