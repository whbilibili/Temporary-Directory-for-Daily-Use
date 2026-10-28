import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { SpreadsheetFile, Workbook } from "@oai/artifact-tool";

const baseDir = path.dirname(fileURLToPath(import.meta.url));
const dataPath = path.join(baseDir, "final_data.json");
const outputPath = path.join(baseDir, "2026青甘大环线亲子自驾游_全攻略.xlsx");
const previewDir = path.join(baseDir, "previews");
const data = JSON.parse(await fs.readFile(dataPath, "utf8"));

const workbook = Workbook.create();
workbook.comments.setSelf({ displayName: "User" });

const palette = {
  navy: "#1F4E78",
  blue: "#D9EAF7",
  teal: "#0F766E",
  white: "#FFFFFF",
  text: "#1F2937",
  muted: "#64748B",
  line: "#CBD5E1",
  green: "#DCFCE7",
  yellow: "#FEF3C7",
  orange: "#FED7AA",
  red: "#FECACA",
  purple: "#EDE9FE",
};

function colLetter(index) {
  let n = index + 1;
  let result = "";
  while (n > 0) {
    const r = (n - 1) % 26;
    result = String.fromCharCode(65 + r) + result;
    n = Math.floor((n - 1) / 26);
  }
  return result;
}

function matrixFromRows(columns, rows) {
  return rows.map((row) => columns.map((column) => {
    const value = row[column.key];
    if (value === undefined) return "待核验";
    if (column.numberFormat === "yyyy-mm-dd" && typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value)) {
      return new Date(`${value}T00:00:00+08:00`);
    }
    return value;
  }));
}

function setColumnWidths(sheet, columns, dataStartRow, dataEndRow) {
  columns.forEach((column, index) => {
    const letter = colLetter(index);
    const width = column.width ?? 16;
    sheet.getRange(`${letter}2:${letter}${Math.max(2, dataEndRow)}`).format.columnWidth = width;
    if (column.wrap !== false) {
      sheet.getRange(`${letter}${dataStartRow}:${letter}${Math.max(dataStartRow, dataEndRow)}`).format.wrapText = true;
    }
    if (column.numberFormat) {
      sheet.getRange(`${letter}${dataStartRow}:${letter}${Math.max(dataStartRow, dataEndRow)}`).format.numberFormat = column.numberFormat;
    }
  });
}

function addTextAlerts(sheet, columns, dataStartRow, dataEndRow) {
  if (dataEndRow < dataStartRow) return;
  const full = sheet.getRange(`A${dataStartRow}:${colLetter(columns.length - 1)}${dataEndRow}`);
  full.conditionalFormats.add("containsText", {
    text: "冲突待核实",
    format: { fill: palette.orange, font: { color: "#9A3412", bold: true } },
  });
  full.conditionalFormats.add("containsText", {
    text: "信息缺口",
    format: { fill: palette.red, font: { color: "#991B1B", bold: true } },
  });
  full.conditionalFormats.add("containsText", {
    text: "待核验",
    format: { fill: palette.yellow, font: { color: "#854D0E" } },
  });
}

function addRiskColors(sheet, columns, dataStartRow, dataEndRow) {
  const idx = columns.findIndex((c) => c.key === "risk_level");
  if (idx < 0 || dataEndRow < dataStartRow) return;
  const letter = colLetter(idx);
  const range = sheet.getRange(`${letter}${dataStartRow}:${letter}${dataEndRow}`);
  [
    ["极高", palette.red, "#991B1B"],
    ["高", palette.orange, "#9A3412"],
    ["中", palette.yellow, "#854D0E"],
    ["低", palette.green, "#166534"],
  ].forEach(([text, fill, color]) => {
    range.conditionalFormats.add("containsText", { text, format: { fill, font: { color, bold: true } } });
  });
}

function addTierColors(sheet, columns, dataStartRow, dataEndRow) {
  const idx = columns.findIndex((c) => c.key === "tier");
  if (idx < 0 || dataEndRow < dataStartRow) return;
  const letter = colLetter(idx);
  const range = sheet.getRange(`${letter}${dataStartRow}:${letter}${dataEndRow}`);
  [
    ["必去", palette.green, "#166534"],
    ["条件性推荐", palette.orange, "#9A3412"],
    ["推荐", palette.blue, "#1D4ED8"],
    ["可选", palette.yellow, "#854D0E"],
    ["可跳过", "#E5E7EB", "#374151"],
  ].forEach(([text, fill, color]) => {
    range.conditionalFormats.add("containsText", { text, format: { fill, font: { color, bold: true } } });
  });
}

function addRatingIcons(sheet, columns, dataStartRow, dataEndRow) {
  if (dataEndRow < dataStartRow) return;
  columns.forEach((column, index) => {
    if (!column.rating) return;
    const letter = colLetter(index);
    sheet.getRange(`${letter}${dataStartRow}:${letter}${dataEndRow}`).conditionalFormats.add("iconSet", {
      iconSet: "5Rating",
      showValue: true,
    });
  });
}

function addSheet(def) {
  const sheet = workbook.worksheets.add(def.name);
  sheet.showGridLines = false;
  const columns = def.columns;
  const rows = data[def.dataKey] ?? [];
  const lastCol = colLetter(columns.length - 1);
  const dataStartRow = 3;
  const dataEndRow = 2 + rows.length;

  sheet.getRange("A1").values = [[`数据最后更新时间：${data.last_updated}｜查询口径：距离/时间/价格均以来源表和查询日期为准；“待核验”不得视为确定结论。`]];
  sheet.getRange(`A1:${lastCol}1`).format = {
    fill: palette.navy,
    font: { bold: true, color: palette.white, size: 11 },
    rowHeight: 25,
    verticalAlignment: "center",
  };

  sheet.getRange(`A2:${lastCol}2`).values = [columns.map((c) => c.label)];
  sheet.getRange(`A2:${lastCol}2`).format = {
    fill: palette.blue,
    font: { bold: true, color: palette.text, size: 10 },
    horizontalAlignment: "center",
    verticalAlignment: "center",
    wrapText: true,
    rowHeight: 36,
    borders: { preset: "doubleBottom", style: "thin", color: palette.navy },
  };

  if (rows.length) {
    sheet.getRange(`A${dataStartRow}:${lastCol}${dataEndRow}`).values = matrixFromRows(columns, rows);
    sheet.getRange(`A${dataStartRow}:${lastCol}${dataEndRow}`).format = {
      font: { color: palette.text, size: 9 },
      verticalAlignment: "top",
      borders: {
        insideHorizontal: { style: "thin", color: "#E2E8F0" },
        bottom: { style: "thin", color: "#E2E8F0" },
      },
    };
  }

  if (def.formulas) def.formulas({ sheet, columns, rows, dataStartRow, dataEndRow });
  setColumnWidths(sheet, columns, dataStartRow, dataEndRow);
  addTextAlerts(sheet, columns, dataStartRow, dataEndRow);
  addRiskColors(sheet, columns, dataStartRow, dataEndRow);
  addTierColors(sheet, columns, dataStartRow, dataEndRow);
  addRatingIcons(sheet, columns, dataStartRow, dataEndRow);

  if (rows.length) {
    const table = sheet.tables.add(`A2:${lastCol}${dataEndRow}`, true, `${def.tableName}`);
    table.style = "TableStyleMedium2";
    table.showFilterButton = true;
    table.showBandedRows = true;
  }

  // Some spreadsheet engines let table styling bleed into the merged note row.
  // Re-apply the reader-facing freshness banner after the table is created.
  sheet.getRange("A1").values = [[`数据最后更新时间：${data.last_updated}｜查询口径：距离/时间/价格均以来源表和查询日期为准；“待核验”不得视为确定结论。`]];
  sheet.getRange(`A1:${lastCol}1`).format = {
    fill: palette.navy,
    font: { bold: true, color: palette.white, size: 11 },
    rowHeight: 25,
    verticalAlignment: "center",
  };

  sheet.freezePanes.freezeRows(2);
  sheet.freezePanes.freezeColumns(def.freezeColumns ?? 1);
  return sheet;
}

const sheets = [
  {
    name: "行程总览",
    dataKey: "overview",
    tableName: "TripOverviewTable",
    freezeColumns: 3,
    columns: [
      ["date", "日期", 12, "yyyy-mm-dd"], ["day", "D序号", 8], ["start", "出发地", 12],
      ["via", "途经节点", 28], ["stay", "住宿地", 12], ["distance_km", "驾车距离(km)", 13, "#,##0"],
      ["drive_pure", "纯驾驶时间", 14], ["drive_reserved", "建议预留驾驶时间", 16],
      ["sightseeing_time", "景点总时间", 13], ["total_time", "当日预计总时长", 15],
      ["departure", "建议出发时间", 13], ["arrival", "预计抵达时间", 13],
      ["intensity", "当日强度", 11], ["altitude", "海拔变化", 18], ["must_see", "必去景点", 24],
      ["optional", "可选景点", 24], ["risk", "重点风险", 34], ["advice", "一句话执行建议", 40],
      ["source_ids", "来源编号", 16], ["verified_date", "最后核验日期", 13, "yyyy-mm-dd"],
    ].map(([key, label, width, numberFormat]) => ({ key, label, width, numberFormat })),
  },
  {
    name: "每日时间轴",
    dataKey: "timeline",
    tableName: "DailyTimelineTable",
    freezeColumns: 3,
    columns: [
      ["date", "日期", 12, "yyyy-mm-dd"], ["start_time", "开始时间", 10], ["end_time", "结束时间", 10],
      ["activity_type", "活动类型", 11], ["place", "地点", 18], ["content", "活动内容", 38],
      ["duration", "预计时长", 12], ["next_distance_km", "前往下一站距离(km)", 16, "#,##0"],
      ["next_drive_time", "前往下一站驾驶时间", 17], ["deletable", "是否可删除", 11],
      ["delete_condition", "删除条件", 30], ["notes", "重点备注", 42],
    ].map(([key, label, width, numberFormat]) => ({ key, label, width, numberFormat })),
  },
  {
    name: "景点大全",
    dataKey: "attractions",
    tableName: "AttractionsTable",
    freezeColumns: 5,
    columns: [
      ["day", "所属日期", 10], ["segment", "所属路段", 22], ["province", "省份", 9], ["city", "城市或地区", 12],
      ["name", "景点名称", 20], ["type", "景点类型", 12], ["route_class", "主线/轻度绕行/远距离扩展", 20],
      ["route_distance", "距主路线距离", 14], ["detour_km", "额外绕行距离(km)", 15, "#,##0"],
      ["detour_time", "额外绕行时间", 15], ["visit_time", "建议游玩时间", 14], ["arrival_period", "建议到达时段", 14],
      ["open_hours", "开放时间", 20], ["ticket", "门票", 20], ["child_policy", "儿童票政策", 24],
      ["senior_policy", "老人票政策", 20], ["reservation", "是否预约", 12], ["advance_days", "建议提前预约天数", 16],
      ["booking_channel", "预约渠道", 24], ["parking", "停车条件", 24], ["toilet", "厕所条件", 20],
      ["food_supply", "餐饮补给", 20], ["altitude_m", "海拔(m)", 11, "#,##0"], ["physical", "体力要求", 12],
      ["altitude_risk", "高反风险", 12], ["motion_risk", "晕车风险", 12], ["sun_wind_risk", "暴晒/风沙风险", 16],
      ["adult_rating", "成人推荐指数", 13, "0"], ["child_rating", "儿童推荐指数", 13, "0"],
      ["photo_rating", "摄影推荐指数", 13, "0"], ["history_rating", "历史文化推荐指数", 15, "0"],
      ["uniqueness", "景观/文化独特性", 15, "0"], ["route_fit", "顺路程度", 12, "0"],
      ["family_fit", "亲子友好度", 13, "0"], ["time_value", "时间投入产出比", 15, "0"],
      ["reputation", "近期口碑稳定性", 15, "0"], ["control", "预约游览可控性", 15, "0"],
      ["cost_value", "费用合理性", 13, "0"], ["constraint", "条件性限制", 24],
      ["score", "综合评分", 11, "0.0"], ["tier", "必去/推荐/可选/跳过", 16], ["reason", "推荐理由", 42],
      ["pros", "高频好评", 32], ["cons", "高频差评", 32], ["pitfall", "避坑提醒", 36],
      ["rain_value", "雨天替代价值", 15], ["confidence", "信息置信度", 13], ["source_ids", "来源编号", 18],
      ["verified_date", "最后核验日期", 13, "yyyy-mm-dd"],
    ].map(([key, label, width, numberFormat]) => ({
      key, label, width, numberFormat,
      rating: ["adult_rating", "child_rating", "photo_rating", "history_rating"].includes(key),
    })),
    formulas: ({ sheet, columns, rows, dataStartRow, dataEndRow }) => {
      if (!rows.length) return;
      const idx = Object.fromEntries(columns.map((c, i) => [c.key, colLetter(i)]));
      for (let r = dataStartRow; r <= dataEndRow; r += 1) {
        sheet.getRange(`${idx.score}${r}`).formulas = [[
          `=${idx.uniqueness}${r}*25%+${idx.route_fit}${r}*20%+${idx.family_fit}${r}*20%+${idx.time_value}${r}*15%+${idx.reputation}${r}*10%+${idx.control}${r}*5%+${idx.cost_value}${r}*5%`,
        ]];
        sheet.getRange(`${idx.tier}${r}`).formulas = [[
          `=IF(AND(${idx.score}${r}>=75,${idx.constraint}${r}<>"无"),"条件性推荐",IF(${idx.score}${r}>=85,"必去",IF(${idx.score}${r}>=75,"推荐",IF(${idx.score}${r}>=60,"可选","可跳过"))))`,
        ]];
      }
      sheet.getRange(`${idx.score}${dataStartRow}:${idx.score}${dataEndRow}`).conditionalFormats.add("dataBar", {
        color: palette.teal,
        gradient: true,
      });
    },
  },
  {
    name: "路段与车程",
    dataKey: "segments",
    tableName: "RouteSegmentsTable",
    freezeColumns: 4,
    columns: [
      ["date", "日期", 12, "yyyy-mm-dd"], ["start", "起点", 16], ["via", "途经点", 24], ["end", "终点", 16],
      ["road", "公路编号", 18], ["distance_km", "驾车距离(km)", 14, "#,##0"], ["map_a", "地图A时间", 14],
      ["map_b", "地图B时间", 14], ["pure_drive", "建议纯驾驶时间", 16], ["reserved_drive", "建议实际预留时间", 17],
      ["mountain_ratio", "山路占比", 12], ["max_altitude_m", "最高海拔(m)", 13, "#,##0"], ["fuel", "加油点", 24],
      ["toilet", "厕所点", 24], ["lunch", "午餐点", 20], ["rest", "停车休息点", 24],
      ["toll", "过路费", 16], ["road_condition", "道路状况", 34], ["closure", "施工或封闭", 36],
      ["risk_level", "风险等级", 11], ["alternate", "备用路线", 38], ["nav", "导航设置建议", 38],
      ["source_ids", "来源编号", 18], ["query_date", "查询日期", 13, "yyyy-mm-dd"],
    ].map(([key, label, width, numberFormat]) => ({ key, label, width, numberFormat })),
  },
  {
    name: "住宿清单",
    dataKey: "hotels",
    tableName: "HotelsTable",
    freezeColumns: 4,
    columns: [
      ["checkin", "入住日期", 12, "yyyy-mm-dd"], ["city", "城市", 11], ["hotel", "酒店名称", 24],
      ["area", "推荐住宿区域", 20], ["rank", "推荐顺序", 11], ["hotel_type", "酒店类型", 12],
      ["price", "参考价格", 18], ["price_date", "价格对应日期", 15], ["room", "房型", 18],
      ["family_room", "家庭房", 12], ["parking", "停车", 18], ["elevator", "电梯", 10], ["ac", "空调", 12],
      ["hot_water", "热水", 18], ["laundry", "洗衣", 16], ["breakfast", "早餐", 22], ["oxygen", "供氧", 16],
      ["altitude_m", "海拔(m)", 11, "#,##0"], ["rating", "近期评分", 11], ["pros", "近期好评", 32],
      ["cons", "近期差评", 34], ["free_cancel", "免费取消", 18], ["route_distance", "距主路线", 16],
      ["suitable", "适合人群", 24], ["unsuitable", "不适合人群", 24], ["platform", "预订平台", 18],
      ["source_ids", "来源编号", 18], ["query_date", "查询日期", 13, "yyyy-mm-dd"],
    ].map(([key, label, width, numberFormat]) => ({ key, label, width, numberFormat })),
  },
  {
    name: "预订与开放时间",
    dataKey: "bookings",
    tableName: "BookingsTable",
    freezeColumns: 3,
    columns: [
      ["date", "日期", 12, "yyyy-mm-dd"], ["item", "项目", 22], ["type", "类型", 12], ["open_hours", "开放时间", 20],
      ["last_entry", "最晚入园", 14], ["booking_date", "建议预约日期", 15], ["release_rule", "开票规则", 28],
      ["channel", "预约渠道", 28], ["documents", "证件要求", 30], ["refund", "退改规则", 30],
      ["current_status", "当前状态", 20], ["completed", "是否完成", 12], ["deadline", "截止时间", 15],
      ["reminder", "重点提醒", 40], ["source_ids", "来源编号", 18],
    ].map(([key, label, width, numberFormat]) => ({ key, label, width, numberFormat })),
  },
  {
    name: "风险与应急",
    dataKey: "risks",
    tableName: "RisksTable",
    freezeColumns: 3,
    columns: [
      ["date", "日期", 13], ["place", "路段或地点", 24], ["risk_type", "风险类型", 16], ["description", "风险说明", 38],
      ["probability", "发生概率", 11], ["impact", "影响程度", 11], ["risk_level", "风险等级", 11],
      ["prevention", "预防措施", 38], ["trigger", "触发条件", 32], ["response", "应急方案", 42],
      ["contact", "联系渠道", 26], ["source_ids", "信息来源", 18], ["verified_time", "最后核验时间", 18],
    ].map(([key, label, width]) => ({ key, label, width })),
  },
  {
    name: "未纳入景点",
    dataKey: "excluded",
    tableName: "ExcludedAttractionsTable",
    freezeColumns: 3,
    columns: [
      ["name", "景点名称", 22], ["region", "所属地区", 16], ["reason", "未纳入原因", 40],
      ["extra_km", "额外距离(km)", 14, "#,##0"], ["extra_time", "额外时间", 14], ["changes_stay", "是否改变住宿顺序", 17],
      ["rating", "推荐指数", 12, "0"], ["when_to_add", "适合什么情况下加入", 40], ["source_ids", "来源编号", 18],
    ].map(([key, label, width, numberFormat]) => ({ key, label, width, numberFormat, rating: key === "rating" })),
  },
  {
    name: "来源与证据",
    dataKey: "sources",
    tableName: "SourcesTable",
    freezeColumns: 4,
    columns: [
      ["id", "来源编号", 12], ["platform", "平台", 16], ["source_type", "来源类型", 15], ["title", "标题", 42],
      ["author", "作者或机构", 24], ["published", "发布时间", 16], ["accessed", "访问日期", 13, "yyyy-mm-dd"],
      ["url", "URL", 55], ["places", "涉及地点", 22], ["supports", "支持的数据或结论", 55],
      ["category", "官方/媒体/OTA/用户内容", 20], ["grade", "可信度等级", 13],
      ["conflict", "是否与其他来源冲突", 17], ["conflict_note", "冲突说明", 34], ["notes", "备注", 36],
    ].map(([key, label, width, numberFormat]) => ({ key, label, width, numberFormat })),
  },
  {
    name: "待核验事项",
    dataKey: "open_items",
    tableName: "OpenItemsTable",
    freezeColumns: 3,
    columns: [
      ["item", "待核验事项", 34], ["date", "影响日期", 14], ["place", "影响地点", 22], ["known", "当前已知信息", 48],
      ["uncertainty", "不确定原因", 38], ["latest_check", "最晚核验日期", 15], ["channel", "建议核验渠道", 34],
      ["action", "核验后操作", 42], ["status", "状态", 14],
    ].map(([key, label, width]) => ({ key, label, width })),
  },
];

for (const def of sheets) addSheet(def);

await fs.mkdir(previewDir, { recursive: true });
for (const def of sheets) {
  const sheet = workbook.worksheets.getItem(def.name);
  const used = sheet.getUsedRange();
  const maxPreviewCols = Math.min(def.columns.length, 12);
  const maxPreviewRows = Math.min((data[def.dataKey] ?? []).length + 2, 18);
  const previewRange = `A1:${colLetter(maxPreviewCols - 1)}${Math.max(3, maxPreviewRows)}`;
  const preview = await workbook.render({
    sheetName: def.name,
    range: previewRange,
    scale: 1,
    format: "png",
  });
  await fs.writeFile(path.join(previewDir, `${def.name}.png`), new Uint8Array(await preview.arrayBuffer()));
}

const inspectSummary = await workbook.inspect({
  kind: "sheet,table",
  maxChars: 6000,
  tableMaxRows: 4,
  tableMaxCols: 8,
});
await fs.writeFile(path.join(baseDir, "workbook_inspect.ndjson"), inspectSummary.ndjson, "utf8");

const formulaErrors = await workbook.inspect({
  kind: "match",
  searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",
  options: { useRegex: true, maxResults: 300 },
  summary: "final formula error scan",
});
await fs.writeFile(path.join(baseDir, "formula_errors.ndjson"), formulaErrors.ndjson, "utf8");

const xlsx = await SpreadsheetFile.exportXlsx(workbook);
await xlsx.save(outputPath);
console.log(JSON.stringify({
  outputPath,
  sheets: sheets.map((s) => s.name),
  rowCounts: Object.fromEntries(sheets.map((s) => [s.name, (data[s.dataKey] ?? []).length])),
}));
