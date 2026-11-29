# 野生动物追踪与研究系统

生态学家、野外考察队员和数据分析师共同追踪野生动物活动轨迹，记录行为观测数据，分析种群迁徙规律后按研究周期汇总报告。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 物种登记 | `species_register` | 物种档案 | 物种名称、保护等级、分布区域 |
| 追踪设备 | `tracking_device` | 设备档案 | 设备编号、设备类型、佩戴对象 |
| 位置记录 | `location_record` | 位置数据 | 设备编号、经纬度、海拔高度 |
| 行为观测 | `behavior_observe` | 观测记录 | 观测对象、行为类型、起止时间 |
| 栖息地调查 | `habitat_survey` | 调查数据 | 调查区域、植被类型、水源距离 |
| 种群普查 | `population_census` | 普查记录 | 普查区域、目标物种、调查方法 |
| 迁徙路线 | `migration_track` | 迁徙路径 | 追踪个体、起点区域、途经区域 |
| 救护记录 | `rescue_record` | 救护档案 | 救护对象、发现地点、伤病情況 |
| 遗传样本 | `genetic_sample` | 样本档案 | 样本编号、来源个体、样本类型 |
| 巡护记录 | `patrol_record` | 巡护日志 | 巡护路线、巡护人员、发现情况 |
| 影像档案 | `photo_archive` | 影像记录 | 拍摄对象、拍摄地点、影像类型 |
| 研究成果 | `research_output` | 研究产出 | 成果标题、研究主题、作者团队 |
| 威胁评估 | `threat_assessment` | 评估报告 | 评估对象、威胁类别、威胁程度 |
| 装备管理 | `equipment_mgmt` | 装备档案 | 装备名称、装备类型、购入日期 |
| 影像公开取用 | `image_access_order` | 影像公开取用单 | 影像编号、素材类型、开放范围、目标受众 |
| 公众宣教 | `public_education` | 宣教资料 | 资料名称、宣教主题、目标受众 |
| 合作项目 | `cooperation_project` | 项目档案 | 项目名称、合作机构、项目周期 |
| 数据分析 | `data_analysis` | 分析记录 | 分析主题、数据来源、分析方法 |
| 年度总结 | `annual_summary` | 总结报告 | 报告年份、覆盖物种、主要发现 |

## 影像公开取用与宣教发布

影像档案的素材不能直接拿去发布：编辑要先从影像档案新增**影像公开取用单**
（模块 key `image_access_order`），把影像编号、素材类型（原片/派生图）、
所属原片、开放范围（公开/内训/课题组内部/受限）和目标受众固定下来。

- **受众权限**：公众通过取用单只能拿到派生素材，原片本体与存储位置一律遮蔽；
  `GET /api/photo_archive/{id}?audience=研究组` 可只读查看原片和存储路径。
  公开范围独立核验，不会按文件名相似自动放行（派生图要自己挂单）。
- **发布**：`POST /api/public_education/{id}/publish` 接收 `audience` 与
  `order`（取用单号）。成功返回发布回执；失败回执同样带 `发布成立: false`
  和「仍可采用的素材」，编辑可据同一裁剪的其它授权单继续发布。
  不传 `order` 的文字资料保留原发布流程。
- **撤销/收紧**：`POST /api/image_access_order/{id}/revoke|restore|scope`。
  范围只能收紧不能放宽；撤销后新提交一律无权取用。
- **下架与追查**：下架会写新的发布回执；
  `GET /api/public_education/receipts/{code}` 与
  `GET /api/image_access_order/{id}/affected` 可按回执/取用单定位受影响的发布。
- 每笔发布尝试（含失败）都记入运行期台账 `publication_receipt`，回执号唯一。

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`，动作可带回执 `receipt`。
- 跨模块的写操作（发布核验、撤销）在同一个 SQLite 写事务里完成，避免两次提交和撤销落在不同快照。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。
