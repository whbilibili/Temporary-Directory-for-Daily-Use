import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const baseDir = path.dirname(fileURLToPath(import.meta.url));
const researchDir = path.join(baseDir, "research");
const route = JSON.parse(await fs.readFile(path.join(researchDir, "route_traffic.json"), "utf8"));
const hotelResearch = JSON.parse(await fs.readFile(path.join(researchDir, "hotels.json"), "utf8"));
let attractionResearch = null;
try {
  attractionResearch = JSON.parse(await fs.readFile(path.join(researchDir, "attractions.json"), "utf8"));
} catch {
  attractionResearch = null;
}

const lastUpdated = "2026-07-31";
const routeByDay = Object.fromEntries(route.days.map((d) => [d.day, d]));
const cityCheckin = {
  西宁: "2026-08-01",
  茶卡: "2026-08-02",
  德令哈: "2026-08-03",
  大柴旦: "2026-08-04",
  敦煌: "2026-08-05",
  嘉峪关: "2026-08-06",
  张掖: "2026-08-07",
};
const citySourcePrefix = {
  西宁: "H-XN", 茶卡: "H-CK", 德令哈: "H-DLH", 大柴旦: "H-DCD",
  敦煌: "H-DH", 嘉峪关: "H-JYG", 张掖: "H-ZY",
};

function hoursRange(day) {
  const d = routeByDay[day];
  return `${d.pure_driving_hours.min}-${d.pure_driving_hours.max}h`;
}
function kmMid(day) {
  const d = routeByDay[day];
  return Math.round((d.total_distance_km.min + d.total_distance_km.max) / 2);
}
function sourcesText(ids = []) {
  return ids.join("、");
}

const overviewMeta = {
  D1: ["西宁", "取车、酒店", "西宁", "低", "约2260m适应", "无刚性景点", "青海省自然资源博物馆/酒店休息", "8/1中雨；取车点未知；首日高原适应", "雨天首日不赶景点，提车后验车、加满油、尽早休息。"],
  D2: ["西宁", "日月山、青海湖", "茶卡", "中高", "2260→约3500→3200→3100m", "青海湖正规景区/合规观景点", "日月山短停", "8/2西宁端小雨；落石、能见度、高反；全日接近上限", "07:30前离开西宁；雨雾大就删日月山停留，不走私人下湖点。"],
  D3: ["茶卡", "茶卡盐湖", "德令哈", "中", "约3100→2980m", "茶卡盐湖（天气合适时）", "可鲁克湖短停", "盐湖暴晒、风大、排队；儿童湿冷", "赶首批入园，午后只转场；镜面条件差时不要耗时等待。"],
  D4: ["德令哈", "小柴旦、大柴旦翡翠湖", "大柴旦", "中", "2980→约3170m", "大柴旦翡翠湖", "海子诗歌陈列馆/德令哈短停", "地震后虽恢复开放仍需复核；暴晒风沙；住宿紧张", "上午转场、下午翡翠湖；若有余震或官方再管控，立即取消景区。"],
  D5: ["大柴旦", "G315 U型公路、当金山、阿克塞", "敦煌", "极高", "3170→高海拔山口→约1140m", "无（驾驶日）", "阿克塞补给", "按原顺序去U型公路会大幅回折；8.5-10.5h；严禁公路拍照", "安全版应取消U型公路，直接走G3011—当金山—敦煌；不接受路中央打卡。"],
  D6: ["敦煌", "莫高窟、瓜州", "嘉峪关", "高", "1140→约1600m", "莫高窟上午场", "瓜州服务区休息", "票务时段不可控；敦煌高温；参观后长转场", "只执行上午票；13:30仍未离开敦煌则取消当晚额外活动。"],
  D7: ["嘉峪关", "嘉峪关关城、张掖七彩丹霞", "张掖", "高", "1600→约1480m", "关城核心区、七彩丹霞", "无", "两大景区叠加；高温暴晒；丹霞日落后入住", "关城控制2.5h，12:00前出发；丹霞不追最后一班观光车。"],
  D8: ["张掖", "肃南、G213九号公路、祁连、S302、峨堡", "西宁", "极高", "1480→平均高海拔山区→2260m", "无（纯转场）", "肃南/祁连补给", "G227封闭；官方绕行8.5-10.5h，严重超过5h；雨灾、落石、高反、疲劳", "推荐拆住祁连并调整D9返程；若必须当日到西宁，06:30前出发且全日不加景点。"],
  D9: ["西宁", "还车点、机场/车站", "返程", "中", "约2260m", "无", "无", "还车点与航班/车次未知；D8晚到导致睡眠不足", "国内航班建议起飞前至少3h到还车点；早班机应前一晚靠近还车点。"],
};

const overview = route.days.map((d) => {
  const [start, via, stay, intensity, altitude, mustSee, optional, risk, advice] = overviewMeta[d.day];
  const sightseeing = {
    D1: "0-2h", D2: "2.5-4h", D3: "3-4h", D4: "2.5-3.5h",
    D5: "0-0.5h", D6: "3.5-4h", D7: "5-6h", D8: "0h", D9: "0h",
  }[d.day];
  const total = {
    D1: "3-6h", D2: "10-12h", D3: "7-8h", D4: "7-8.5h",
    D5: "原案11-13h；安全版7-8h", D6: "10-11h", D7: "10-11h", D8: "11-13h", D9: "按返程时刻",
  }[d.day];
  const dep = { D1: "按抵达", D2: "07:00-07:30", D3: "07:30", D4: "08:00", D5: "07:00", D6: "按票面提前30分钟", D7: "08:00", D8: "06:00-06:30", D9: "按航班前3小时" }[d.day];
  const arr = { D1: "18:00前", D2: "18:30前", D3: "17:30前", D4: "18:00前", D5: "安全版18:00前", D6: "18:30前", D7: "19:30前", D8: "18:00-20:00（不确定）", D9: "待核验" }[d.day];
  return {
    date: d.date, day: d.day, start, via, stay, distance_km: kmMid(d.day),
    drive_pure: hoursRange(d.day), drive_reserved: `${d.pure_driving_hours.min + 0.5}-${d.pure_driving_hours.max + 1.5}h`,
    sightseeing_time: sightseeing, total_time: total, departure: dep, arrival: arr,
    intensity, altitude, must_see: mustSee, optional, risk, advice,
    source_ids: sourcesText(d.source_ids), verified_date: lastUpdated,
  };
});

const timeline = [];
function addTimeline(date, rows) {
  for (const row of rows) timeline.push({ date, ...row });
}
addTimeline("2026-08-01", [
  ["按抵达", "+60分钟", "驾驶", "西宁取车点", "验车：轮胎/备胎/玻璃/油量/儿童约束系统；拍摄车况", "1h", 0, "待核验", "否", "刚性安全步骤", "8/1中雨，优先室内完成交接"],
  ["取车后", "+30分钟", "加油", "正规加油站", "加满油并记录油品；下载青海/甘肃离线地图", "0.5h", 0, "待核验", "否", "刚性安全步骤", "确认租车合同是否允许D8官方绕行"],
  ["下午", "17:00", "入住", "西宁酒店", "办理入住、确认停车及次日早餐", "0.5h", 0, "待核验", "否", "无", "首日适应高原"],
  ["17:00", "19:00", "景点", "西宁市内", "雨势小且全员状态好可选室内博物馆；否则休息", "0-2h", 0, "0h", "是", "降雨/疲劳/高反", "不安排远郊"],
  ["19:00", "21:00", "用餐", "酒店附近", "清淡晚餐、补水、早睡", "2h", 0, "0h", "否", "无", "不饮酒、不剧烈运动"],
].map(([start_time,end_time,activity_type,place,content,duration,next_distance_km,next_drive_time,deletable,delete_condition,notes])=>({start_time,end_time,activity_type,place,content,duration,next_distance_km,next_drive_time,deletable,delete_condition,notes})));
addTimeline("2026-08-02", [
  ["06:45","07:15","用餐","西宁酒店","早餐并复核G6/日月山天气、落石和实时导航","0.5h",100,"1.5-2h","否","无","西宁端预报小雨"],
  ["07:15","09:15","驾驶","西宁→日月山","走高速/导航推荐道路，雨雾减速","2h",0,"0h","否","无","不走陌生村道"],
  ["09:15","10:00","景点","日月山","仅短停；低能见度或大雨直接删除","0.75h",75,"1-1.5h","是","大雨、起雾、儿童不适","停车只进正规停车区"],
  ["10:00","11:30","驾驶","日月山→青海湖正规景区","按导航前往二郎剑或已确认正规入口","1.5h",0,"0h","否","无","避开私人低价下湖点"],
  ["11:30","14:30","景点","青海湖","含简餐；风雨大时缩短","3h",150,"2-2.5h","否","官方临时关闭时删除","高反、风寒和排队"],
  ["14:30","17:00","驾驶","青海湖→茶卡镇","途中正规服务区休息一次","2.5h",0,"0h","否","无","不摸黑到镇"],
  ["17:00","18:00","入住","茶卡镇","入住、确认次日早入园与早餐","1h",0,"0h","否","无","房价/取消政策以订单为准"],
  ["18:00","20:00","用餐","茶卡镇","晚餐、补水、早睡","2h",0,"0h","否","无","不再安排盐湖夜游"],
].map(([start_time,end_time,activity_type,place,content,duration,next_distance_km,next_drive_time,deletable,delete_condition,notes])=>({start_time,end_time,activity_type,place,content,duration,next_distance_km,next_drive_time,deletable,delete_condition,notes})));
addTimeline("2026-08-03", [
  ["07:00","07:30","用餐","茶卡镇","早餐、查看风力与景区公告","0.5h",5,"0.2h","否","无","带防晒与外套"],
  ["07:30","08:00","驾驶","酒店→茶卡盐湖","前往官方游客中心停车场","0.5h",0,"0h","否","无","不去未确认入口"],
  ["08:00","12:00","景点","茶卡盐湖","早入园；小火车为可选，控制4小时内","4h",5,"0.2h","否","大风/关闭时删除","镜面效果受天气影响"],
  ["12:00","13:00","用餐","茶卡镇","午餐与补给","1h",210,"2.8-3.3h","否","无","离镇前加油"],
  ["13:00","16:30","驾驶","茶卡→德令哈","G0612等导航推荐路线，中途休息","3.5h",0,"0h","否","无","区间测速"],
  ["16:30","17:30","入住","德令哈","入住、洗衣、休息","1h",0,"0h","否","无","第二天无需早起过度"],
  ["17:30","19:00","景点","德令哈市内","状态好可在巴音河/海子纪念点短停","1.5h",0,"0h","是","疲劳或降雨","不加远距离景点"],
].map(([start_time,end_time,activity_type,place,content,duration,next_distance_km,next_drive_time,deletable,delete_condition,notes])=>({start_time,end_time,activity_type,place,content,duration,next_distance_km,next_drive_time,deletable,delete_condition,notes})));
addTimeline("2026-08-04", [
  ["07:30","08:00","用餐","德令哈酒店","早餐并确认大柴旦地震后开放状态","0.5h",0,"0h","否","无","查看海西州文旅公告"],
  ["08:00","11:00","驾驶","德令哈→大柴旦","主路转场；中途正规点休息","3h",0,"0h","否","无","戈壁路段防横风"],
  ["11:00","12:00","入住","大柴旦","先放行李/确认停车，房未好则寄存","1h",0,"0h","否","无","镇区旺季拥堵"],
  ["12:00","13:00","用餐","大柴旦镇","午餐、加油、补水","1h",12,"0.3h","否","无","D5出发前需满油"],
  ["13:00","13:30","驾驶","大柴旦→翡翠湖","官方道路","0.5h",0,"0h","否","无","以现场引导为准"],
  ["13:30","17:00","景点","大柴旦翡翠湖","游玩2.5-3.5h，防晒防风","3.5h",12,"0.3h","否","临时关停则取消","地震后恢复开放仍须复核"],
  ["17:00","18:00","驾驶","翡翠湖→大柴旦酒店","返回镇区","1h",0,"0h","否","无","不在无人区等天黑"],
  ["18:00","20:00","用餐","大柴旦镇","晚餐、早睡","2h",0,"0h","否","无","准备D5安全版"],
].map(([start_time,end_time,activity_type,place,content,duration,next_distance_km,next_drive_time,deletable,delete_condition,notes])=>({start_time,end_time,activity_type,place,content,duration,next_distance_km,next_drive_time,deletable,delete_condition,notes})));
addTimeline("2026-08-05", [
  ["06:30","07:00","用餐","大柴旦酒店","早餐；复核G3011/当金山路况","0.5h",0,"0h","否","无","建议执行取消U型公路的安全版"],
  ["07:00","07:20","加油","大柴旦镇","加满油、备水、检查胎压","0.3h",0,"0h","否","无","阿克塞为关键补给"],
  ["07:20","12:30","驾驶","大柴旦→当金山→阿克塞","G3011/导航推荐主路","5h",0,"0h","否","无","长下坡不空挡；隧道照明风险"],
  ["12:30","13:30","用餐","阿克塞","午餐、厕所、再次加油","1h",0,"0h","否","无","司机轮换"],
  ["13:30","16:30","驾驶","阿克塞→敦煌","主路转场","3h",0,"0h","否","无","以安全版时间为准"],
  ["16:30","17:30","入住","敦煌","入住休息","1h",0,"0h","否","无","敦煌预报高温"],
  ["17:30","19:30","景点","鸣沙山月牙泉","仅在提前抵达、全员状态好且已预约时可选","0-2h",0,"0h","是","晚到/疲劳/无票/高温","不作为主计划"],
  ["19:30","21:00","用餐","敦煌市区","晚餐，整理莫高窟证件","1.5h",0,"0h","否","无","次日必须按票面时间"],
].map(([start_time,end_time,activity_type,place,content,duration,next_distance_km,next_drive_time,deletable,delete_condition,notes])=>({start_time,end_time,activity_type,place,content,duration,next_distance_km,next_drive_time,deletable,delete_condition,notes})));
addTimeline("2026-08-06", [
  ["按票面-45分钟","按票面","驾驶","敦煌酒店→莫高窟数字展示中心","只去数字展示中心，不直接开往窟区","0.5h",0,"0h","否","无","证件、纸质购票信息单规则按官方"],
  ["按票面","约4小时后","景点","莫高窟","常规参观；洞窟内严禁摄影","3.5-4h",0,"0h","否","官方天气停开时删除","只认官方票务"],
  ["参观后","13:00","用餐","敦煌/数字中心周边","简餐并取行李","1h",0,"0h","否","无","最迟13:30离开敦煌"],
  ["13:00","18:00","驾驶","敦煌→瓜州→嘉峪关","G30等导航推荐路线；瓜州休息","4.5-5h",0,"0h","否","无","司机至少轮换一次"],
  ["18:00","19:00","入住","嘉峪关","入住、停车","1h",0,"0h","否","无","不再叠加关城夜游"],
  ["19:00","20:30","用餐","酒店附近","晚餐、早睡","1.5h",0,"0h","否","无","次日双景区"],
].map(([start_time,end_time,activity_type,place,content,duration,next_distance_km,next_drive_time,deletable,delete_condition,notes])=>({start_time,end_time,activity_type,place,content,duration,next_distance_km,next_drive_time,deletable,delete_condition,notes})));
addTimeline("2026-08-07", [
  ["07:30","08:00","用餐","嘉峪关酒店","早餐、退房","0.5h",0,"0h","否","无","行李放车内隐蔽处"],
  ["08:00","08:30","驾驶","酒店→嘉峪关关城","正规停车场","0.5h",0,"0h","否","无","提前核实开园"],
  ["08:30","11:00","景点","嘉峪关关城","核心区2.5h；放弃长距离叠加点","2.5h",0,"0h","否","临时关闭","注意暴晒"],
  ["11:00","12:00","用餐","嘉峪关市区","午餐、加油","1h",230,"2.5-3h","否","无","12:00前离开"],
  ["12:00","15:00","驾驶","嘉峪关→张掖七彩丹霞","G30主路","3h",0,"0h","否","无","中途服务区休息"],
  ["15:00","18:30","景点","张掖七彩丹霞","普通游览；不要拖至最后班次","3.5h",40,"0.7h","否","恶劣天气/关闭","景区4/28-8/31公告5:30-19:00"],
  ["18:30","19:30","驾驶","丹霞→张掖酒店","入住市区、方便D8东南向出城","1h",0,"0h","否","无","当晚再次核实D8"],
  ["19:30","20:30","补给","张掖","加满油、备水和早餐、下载离线图","1h",0,"0h","否","无","致电12328"],
].map(([start_time,end_time,activity_type,place,content,duration,next_distance_km,next_drive_time,deletable,delete_condition,notes])=>({start_time,end_time,activity_type,place,content,duration,next_distance_km,next_drive_time,deletable,delete_condition,notes})));
addTimeline("2026-08-08", [
  ["05:45","06:15","用餐","张掖酒店","早餐/打包、最终查青甘12328和双地图","0.5h",0,"0h","否","无","任何关闭都不得强行穿越"],
  ["06:15","08:00","驾驶","张掖→肃南","G213","1.75h",0,"0h","否","无","张掖出发即满油"],
  ["08:00","08:30","休息","肃南县城","厕所、加油、路况二次确认","0.5h",0,"0h","否","无","天气恶化即回张掖"],
  ["08:30","12:30","驾驶","肃南→祁连县","G213九号公路","4h",0,"0h","否","无","高寒山区、平均海拔高、弯坡多"],
  ["12:30","13:30","用餐","祁连县城","午餐、加油、司机状态评估","1h",0,"0h","否","无","任一司机困倦改住祁连"],
  ["13:30","15:00","驾驶","祁连→峨堡收费站","S302","1.5h",0,"0h","否","无","雨天防泥石流"],
  ["15:00","18:30","驾驶","峨堡→西宁","G0611","3.5h",0,"0h","否","无","隧道施工、避免疲劳"],
  ["18:30","19:30","入住","西宁","入住并确认还车安排","1h",0,"0h","否","无","预计时间不含拥堵/临时管制"],
  ["全日","+2h机动","应急预留","D8全线","保留天气、堵车、管制与儿童休息缓冲","2h",0,"0h","否","无","推荐拆住祁连，原案仅应急执行"],
].map(([start_time,end_time,activity_type,place,content,duration,next_distance_km,next_drive_time,deletable,delete_condition,notes])=>({start_time,end_time,activity_type,place,content,duration,next_distance_km,next_drive_time,deletable,delete_condition,notes})));
addTimeline("2026-08-09", [
  ["按航班前3小时","按门店要求","驾驶","西宁酒店→还车点","预留城市交通与加油","待核验",0,"待核验","否","无","门店/航班未提供"],
  ["还车前","+45分钟","加油","还车点附近正规加油站","按合同补足油量并留小票","0.5h",0,"0h","否","无","避免机场油站排队"],
  ["还车","+45-60分钟","休息","租车门店","验车、结算违章/押金、取行李","1h",0,"待核验","否","无","保留车况照片"],
  ["还车后","起飞前90分钟","应急预留","机场/车站","安检与儿童用餐缓冲","1.5h+",0,"0h","否","无","早班机需调整D8住宿位置"],
].map(([start_time,end_time,activity_type,place,content,duration,next_distance_km,next_drive_time,deletable,delete_condition,notes])=>({start_time,end_time,activity_type,place,content,duration,next_distance_km,next_drive_time,deletable,delete_condition,notes})));

const segments = [];
for (const day of route.days) {
  for (const segment of day.segments) {
    const distanceMatch = String(segment.distance_km).match(/\d+/g);
    const distanceKm = distanceMatch ? Math.round(distanceMatch.map(Number).reduce((a,b)=>a+b,0) / distanceMatch.length) : 0;
    segments.push({
      date: day.date, start: segment.from, via: day.route, end: segment.to,
      road: segment.roads, distance_km: distanceKm,
      map_a: "高德实时结果未取得（信息缺口）", map_b: "百度实时结果未取得（信息缺口）",
      pure_drive: segment.pure_driving, reserved_drive: `${segment.pure_driving}另加15%-25%机动`,
      mountain_ratio: /山|垭口|高寒|长下坡/.test(segment.terrain_altitude) ? "中-高" : "低-中",
      max_altitude_m: /平均海拔约4000/.test(segment.terrain_altitude) ? 4000 : "待核验",
      fuel: segment.fuel_food_toilet, toilet: segment.fuel_food_toilet,
      lunch: /阿克塞/.test(segment.fuel_food_toilet) ? "阿克塞" : /祁连/.test(segment.fuel_food_toilet) ? "祁连县城" : "沿线正规城镇/服务区",
      rest: segment.fuel_food_toilet, toll: "待双地图与收费站核验",
      road_condition: segment.terrain_altitude, closure: segment.risks,
      risk_level: ["D5","D8"].includes(day.day) ? "高" : /封闭|落石|泥石流|沉降|停电/.test(segment.risks) ? "中-高" : "中",
      alternate: segment.backup, nav: day.day === "D8" ? "强制途经：肃南、祁连县、峨堡；峨堡后上G0611；禁止选旧G227" : "出发当日用高德+百度双查，保存截图",
      source_ids: sourcesText(day.source_ids), query_date: lastUpdated,
    });
  }
}

const hotels = [];
for (const city of hotelResearch.cities) {
  for (const candidate of city.candidates) {
    const f = candidate.facilities;
    hotels.push({
      checkin: cityCheckin[city.city], city: city.city, hotel: candidate.hotel,
      area: city.preferred_area, rank: candidate.rank, hotel_type: /民宿|客栈/.test(candidate.hotel) ? "民宿/客栈" : "酒店",
      price: candidate.price_reference_cny, price_date: "2026-08对应日实时价待核验", room: "优先2间相邻双床；或家庭房+双床",
      family_room: f.family_room, parking: f.parking, elevator: f.elevator, ac: f.air_conditioning,
      hot_water: f.hot_water, laundry: f.laundry, breakfast: f.breakfast, oxygen: f.oxygen,
      altitude_m: city.altitude_m ?? "城市级海拔待核验", rating: "近期评分未统一抓取；看近一年差评",
      pros: candidate.recent_review_summary.positive, cons: candidate.recent_review_summary.negative,
      free_cancel: candidate.cancellation_policy, route_distance: city.next_day_main_route,
      suitable: "4大1小自驾；重视停车/洗衣/卫生稳定", unsuitable: candidate.budget_fit === "待核验" ? "预算刚性且拒绝价格波动者" : "待核验",
      platform: "携程/酒店官方；下单页实时比较", source_ids: `${citySourcePrefix[city.city]}-${candidate.rank}`,
      query_date: lastUpdated,
    });
  }
}

const fallbackAttractions = [
  ["D1","西宁市内","青海","西宁","青海省自然资源博物馆","博物馆","主线",0,0,"0h","1.5-2.5h","下午","待核验","待核验","待核验","待核验","可能需要","0-3天","官方渠道","正规停车待核验","馆内","市区","2260","低","低","低","低",4,4,3,3,74,95,88,82,75,72,90,"开放/预约待核验","雨天亲子备选，适合首日低强度适应","室内、自然科普","开放信息缺口","不要为它远郊折返","高","中","A-LOCAL","2026-07-31"],
  ["D2","西宁—青海湖","青海","湟源/共和","日月山景区","自然/历史","主线",0,0,"0h","0.5-1h","上午","待核验","待核验","待核验","待核验","待核验","0","官方渠道","正规停车区","待核验","少","3520","低-中","中","中","中-高",4,3,4,3,78,95,68,70,65,65,70,"大雨、起雾或儿童高反","顺路但天气和能见度决定价值","高原垭口、文成公主文化","商业化、天气差体验低","雨雾时直接跳过","低","中","A-ROAD、A-NMC","2026-07-31"],
  ["D2","西宁—茶卡","青海","海南州","青海湖二郎剑景区","湖泊","主线",0,0,"0h","2.5-3.5h","中午","待核验","待核验","6岁政策待核验","待核验","建议预约","立即","景区官方","正规停车场","景区内","景区内","3200","低-中","中","低","高",5,5,5,2,92,90,88,80,80,70,65,"降雨/强风/高反","代表性强、亲子自然体验突出","大湖景观、正规设施","旺季排队、商业化","拒绝私人低价下湖点","低","中","A-NMC、待补官方","2026-07-31"],
  ["D3","茶卡—德令哈","青海","乌兰","天空之镜茶卡盐湖","盐湖","主线",0,0,"0h","3-4h","早晨","旺季公告按当日官方","60元级信息待官方订单复核","6岁政策待核验","待核验","建议预约","立即","景区官方","大型停车场","景区内","景区内","3100","中","中","低","高",5,5,5,1,90,98,82,72,72,70,60,"强风/降雨/镜面差","知名度高但体验高度依赖天气和客流","出片、盐湖小火车","排队、风大、鞋湿冷","小火车按体力选；不等待完美倒影","低","中","待补官方","2026-07-31"],
  ["D3","茶卡—德令哈","青海","海西州","可鲁克湖景区","湖泊/湿地","轻度绕行",15,30,"0.5-0.8h","0.5-1h","下午","待核验","待核验","待核验","待核验","待核验","0","现场/官方","待核验","待核验","少","2810","低","低","低","中",3,3,3,1,62,72,68,70,60,70,70,"到达晚或儿童疲劳","与青海湖重复度高，只作休息式短停","安静、湿地","设施和开放信息不足","当天晚到直接删除","低","低","待核验","2026-07-31"],
  ["D4","德令哈—大柴旦","青海","大柴旦","大柴旦翡翠湖","盐湖","主线",0,0,"0h","2.5-3.5h","下午","恢复开放；时段待核验","待核验","待核验","待核验","建议预约","立即","景区官方/海西文旅","正规停车区","景区内","景区内有限","3170","中","中","低","高",5,5,5,1,94,98,86,82,80,70,65,"地震余震/再次管控/大风","6月地震后已恢复，但必须当天复核安全公告","颜色丰富、拍照强","暴晒风大、设施跨度大","只走开放区域；不进矿区/保护区","低","高","A-DCD-REOPEN","2026-07-31"],
  ["D5","大柴旦—敦煌","青海","海西州","G315 U型公路K766-K783","公路景观","远距离扩展",150,250,"3.5-5h回折","0h（禁止停车打卡）","不适用","非景区","0","不适用","不适用","不适用","不适用","无","不得停车","无","无","约3000","不适用","中","低","高",1,1,2,1,45,10,20,10,40,95,90,"原始路线结构性回折+违法停车风险","不应作为景点；从安全主计划删除","仅行车远观公路起伏","货车多、事故和执法风险","严禁路肩/路中停车、逗留、横穿","无","高","S7、S8、S9、S10","2026-07-31"],
  ["D5","大柴旦—敦煌","甘肃","阿克塞","阿克塞县补给停靠","补给/休息","主线",0,0,"0h","1h","中午","城镇公共服务","按消费","不适用","不适用","不适用","0","不适用","正规停车","公共厕所","餐饮加油","约1700","低","低","低","高",4,4,2,2,60,100,90,90,80,100,85,"无","长驾驶日最重要的安全停靠点，不是观光打卡","加油餐饮厕所集中","不以观景为目的","司机必须休息和轮换","中","高","S12、S14","2026-07-31"],
  ["D5","大柴旦—敦煌","甘肃","敦煌","鸣沙山月牙泉","沙漠","轻度绕行",10,20,"0.5h","2-3h","傍晚","待核验","待核验","6岁政策待核验","待核验","建议预约","立即","景区官方","正规停车","景区内","景区内","约1139","中","低","中","极高",5,5,5,2,92,75,85,65,78,65,60,"D5超长驾驶/高温/预约","景观强但不应默认叠加在D5","沙漠和月牙泉、儿童兴趣高","晒、沙、项目加价、体力消耗","仅提前到达且休息后加入","低","中","待核验","2026-07-31"],
  ["D6","敦煌—嘉峪关","甘肃","敦煌","莫高窟","世界文化遗产","主线",0,0,"0h","3.5-4h","上午","08:00-18:00；16:10停检","常规238/优惠148/特优20；应急100等","6周岁含以上至18周岁优惠票；须证件","60-70优惠；70+特优，按官方","必须","已在售票窗口，立即查","莫高窟参观预约网小程序/官网","数字展示中心停车","展馆/窟区","有","约1139","中","低","低","中",5,5,3,5,100,100,92,95,90,45,75,"必须拿到上午票；天气可能停开","全线文化核心，但票务控制D6能否执行","专业讲解、千年艺术","旺季票难、洞内不能拍照","只认官方；不要直接开到窟区","高","高","A-MGK-2026、A-MGK-TICKET","2026-07-31"],
  ["D7","嘉峪关—张掖","甘肃","嘉峪关","嘉峪关关城","历史遗址","主线",0,0,"0h","2-2.5h","上午","待核验","待核验","待核验","待核验","建议预约","立即","官方渠道","正规停车场","景区内","景区内","1600","中","低","低","高",5,4,4,5,90,98,82,82,78,70,70,"D7还要赶丹霞","历史价值高，需严格控时","长城文化、讲解价值","暴晒、景区跨度大","只游核心区，不叠加悬壁长城/第一墩","低","中","待核验","2026-07-31"],
  ["D7","嘉峪关—张掖","甘肃","临泽","张掖七彩丹霞","丹霞","主线",0,0,"0h","3-3.5h","15:00-18:30","4/28-8/31 05:30-19:00","首道门票70元，自2026-01-05执行；观光车另核","儿童优惠按国家/省市政策，细则待订单","待核验","建议预约","立即","景区官方","正规停车场","景区内","景区内","约1700","中","低","低","极高",5,5,5,2,95,95,88,82,82,70,70,"降雨/大风/D7时间冲突","景观独特且顺路，傍晚光线好","色彩、观光车串联","晒、排队、最后班次风险","不追最后一班；深度游18:00截止入园","低","高","A-ZY-PRICE、B-ZY-HOURS","2026-07-31"],
  ["D8","张掖—西宁","甘肃/青海","肃南—祁连","祁连山9号公路沿线","公路景观","主线",0,0,"0h","只在正规节点短停","白天","道路非景区","0","不适用","不适用","不适用","不适用","无","只进正规观景停车节点","城镇/已建旅游厕所","肃南/祁连","平均高海拔约4000","中-高","高","高","中",4,3,5,2,88,100,55,40,60,90,95,"D8超长、天气和道路管制","只能作为通行风景，不得演变为景点日","祁连山风光","弯坡、高反、补给稀、地灾","不在无名路肩停车；不下公路进保护区","无","高","S1、S3、S4、S5、S6","2026-07-31"],
];
const attrKeys = ["day","segment","province","city","name","type","route_class","route_distance","detour_km","detour_time","visit_time","arrival_period","open_hours","ticket","child_policy","senior_policy","reservation","advance_days","booking_channel","parking","toilet","food_supply","altitude_m","physical","altitude_risk","motion_risk","sun_wind_risk","adult_rating","child_rating","photo_rating","history_rating","uniqueness","route_fit","family_fit","time_value","reputation","control","cost_value","constraint","reason","pros","cons","pitfall","rain_value","confidence","source_ids","verified_date"];
let attractions = fallbackAttractions.map((values) => Object.fromEntries(attrKeys.map((key, i) => [key, values[i]])));

if (attractionResearch?.attractions?.length) {
  const transformed = attractionResearch.attractions.map((a) => ({
    day: a.day ?? a.date ?? "待核验", segment: a.segment ?? a.route_segment ?? "待核验",
    province: a.province ?? "待核验", city: a.city ?? a.region ?? "待核验", name: a.name,
    type: a.type ?? "待核验", route_class: a.route_class ?? a.category ?? "待核验",
    route_distance: a.route_distance ?? a.detour ?? "待核验", detour_km: a.detour_km ?? "待核验", detour_time: a.detour_time ?? a.detour ?? "待核验",
    visit_time: a.visit_time ?? a.suggested_duration ?? "待核验", arrival_period: a.arrival_period ?? a.best_time ?? "待核验", open_hours: a.open_hours ?? a.opening_hours ?? "待核验",
    ticket: a.ticket ?? "待核验", child_policy: a.child_policy ?? "待核验", senior_policy: a.senior_policy ?? "待核验",
    reservation: a.reservation ?? "待核验", advance_days: a.advance_days ?? "待核验", booking_channel: a.booking_channel ?? a.reservation ?? "待核验",
    parking: a.parking ?? "待核验", toilet: a.toilet ?? a.toilets_food ?? "待核验", food_supply: a.food_supply ?? a.toilets_food ?? "待核验",
    altitude_m: a.altitude_m ?? "待核验", physical: a.physical ?? "待核验", altitude_risk: a.altitude_risk ?? a.risks?.altitude ?? "待核验",
    motion_risk: a.motion_risk ?? a.risks?.carsickness ?? "待核验", sun_wind_risk: a.sun_wind_risk ?? a.risks?.sun_wind ?? "待核验",
    adult_rating: a.adult_rating ?? a.stars?.adult ?? 3, child_rating: a.child_rating ?? a.stars?.child ?? 3, photo_rating: a.photo_rating ?? a.stars?.photo ?? 3,
    history_rating: a.history_rating ?? a.stars?.history ?? 3, uniqueness: a.uniqueness ?? a.scores?.uniqueness ?? (a.ratings?.uniqueness ? a.ratings.uniqueness * 20 : 60),
    route_fit: a.route_fit ?? a.scores?.route_fit ?? (a.ratings?.route_fit ? a.ratings.route_fit * 20 : 60), family_fit: a.family_fit ?? a.scores?.family_fit ?? (a.ratings?.family ? a.ratings.family * 20 : 60),
    time_value: a.time_value ?? a.scores?.time_value ?? (a.ratings?.time_value ? a.ratings.time_value * 20 : 60), reputation: a.reputation ?? a.scores?.reputation ?? (a.ratings?.recent_reputation ? a.ratings.recent_reputation * 20 : 60),
    control: a.control ?? a.scores?.control ?? (a.ratings?.control ? a.ratings.control * 20 : 60), cost_value: a.cost_value ?? a.scores?.cost_value ?? (a.ratings?.cost ? a.ratings.cost * 20 : 60),
    constraint: a.constraint ?? `${a.classification ?? "未分级"}；长途后：${a.after_long_drive ?? "待核验"}`, reason: a.reason ?? "待核验",
    pros: Array.isArray(a.pros ?? a.praise) ? (a.pros ?? a.praise).join("；") : (a.pros ?? a.praise ?? "待核验"),
    cons: Array.isArray(a.cons ?? a.complaints) ? (a.cons ?? a.complaints).join("；") : (a.cons ?? a.complaints ?? "待核验"),
    pitfall: Array.isArray(a.pitfall ?? a.tips) ? (a.pitfall ?? a.tips).join("；") : (a.pitfall ?? a.tips ?? "待核验"),
    rain_value: a.rain_value ?? a.rainy_day ?? "低", confidence: a.confidence ?? "中",
    source_ids: sourcesText((a.source_ids ?? []).map((id) => `AT-${id}`)), verified_date: lastUpdated,
  }));
  const existing = new Set(transformed.map((a) => a.name));
  attractions = [...transformed, ...attractions.filter((a) => !existing.has(a.name))];
}

const bookings = [
  ["2026-08-06","莫高窟","景区","旺季08:00-18:00","16:10停止检票","立即（已处售票窗口）","实名分时预约；常规6000张/日，应急12000张/日","莫高窟参观预约网微信小程序/官网","全员有效身份证件；6岁儿童按证件购优惠票","强降雨/强沙尘停开，未核销票按官方办理全额退","需立即检查上午票","待人工确认","2026-07-31","只认官方，第三方所谓代抢存在失效和信息泄露风险","A-MGK-2026、A-MGK-TICKET"],
  ["2026-08-03","茶卡盐湖","景区","旺季时段待订单核验","待核验","立即","官方旺季运营公告为准","景区官方渠道","儿童身份证/户口本","按订单价包","开放，具体时段待核验","待人工确认","2026-08-02 20:00","风雨会调整或临时关闭","待补官方"],
  ["2026-08-02","青海湖正规景区","景区","待核验","待核验","立即","官方分时/库存为准","景区官方渠道","全员证件","按订单","待核验","待人工确认","2026-08-01 20:00","拒绝私人低价下湖点","待补官方"],
  ["2026-08-04","大柴旦翡翠湖","景区","恢复开放，具体时段待核验","待核验","立即","地震后6/27恢复；当天仍查公告","海西州文旅/景区官方","全员证件","按订单","已恢复开放","待人工确认","2026-08-04 08:00","余震、强风或再管控即取消","A-DCD-REOPEN"],
  ["2026-08-07","嘉峪关文物景区","景区","2026暑期时段待核验","待核验","立即","散客预售期未从公开页核出","景区官方小程序","全员证件","按订单","待核验","待人工确认","2026-08-06 20:00","只游关城核心，控时2.5h","H-BOOK-JYG"],
  ["2026-08-07","张掖七彩丹霞","景区","05:30-19:00","普通游览最晚按官方；深度游18:00","立即","2026首道门票70元；预售期实时核验","景区官方渠道","全员证件","按订单","开放时段已公告","待人工确认","2026-08-06 20:00","不要卡最后一班观光车","A-ZY-PRICE、B-ZY-HOURS"],
  ["2026-08-01至08-08","全程酒店（至少2间）","住宿","全天入住规则见订单","通常18:00前保留待确认","立即","逐酒店逐价包；同一订单锁2间","OTA+酒店官方电话","入住人证件；儿童早餐政策","取消随价包变化","实时库存/价均待核验","待人工确认","2026-07-31","电话确认相邻房、无烟、安静侧、停车、早餐、供氧房型","H-SOURCES"],
  ["2026-08-01","租车","交通","按门店","待核验","立即","大六座SUV、儿童约束系统、三驾驶员备案","租车公司官方","三人驾驶证/身份证/信用卡或支付账户","按合同","待核验","待人工确认","2026-07-31","书面确认D8官方绕行可走、异地救援、轮胎玻璃保障","待核验"],
  ["2026-08-09","西宁还车","交通","按门店/航班","建议起飞前3h到还车点","立即确认","门店营业/夜间还车/接驳规则","租车公司官方","合同、车钥匙、油票","按合同","待核验","待人工确认","2026-08-01","返程时刻未提供，无法确认缓冲","待核验"],
].map(([date,item,type,open_hours,last_entry,booking_date,release_rule,channel,documents,refund,current_status,completed,deadline,reminder,source_ids])=>({date,item,type,open_hours,last_entry,booking_date,release_rule,channel,documents,refund,current_status,completed,deadline,reminder,source_ids}));

const risks = [
  ["D1-D4/D8","青海高海拔路段","高反","一般2500m以上可出现高原反应；儿童症状表达有限","中","高","高","首日休息、缓慢活动、补水；药物须医生指导","持续头痛、呕吐、胸闷、步态异常或精神状态改变","立即停止上升并下撤/就医；不要靠吸氧掩盖恶化继续赶路","120/当地急救；正规医院","A-NHC","2026-07-31"],
  ["D2","西宁—日月山—青海湖","暴雨/落石/低能见度","8/2西宁端预报小雨；G109湟源段有落石隐患","中","高","高","早出发、双地图与官方路况；雨雾降速","大雨、能见度低、落石警示或管制","删除日月山，走官方高速/在安全区等待","青海12328、交警","S1、A-NMC-XN","2026-07-31 08:00"],
  ["D3-D7","盐湖/戈壁/敦煌/丹霞","暴晒/风沙","紫外线、干燥与沙尘影响儿童、眼睛和相机","高","中","中","帽子、防晒、墨镜、口罩、补水；避正午","儿童皮肤灼痛、眼睛进沙、沙尘预警","缩短户外，进室内/车内，必要时就医","景区医务室/120","景区公告、NMC","2026-07-31"],
  ["D4","大柴旦","地震/余震","6月6.3级地震后曾全域关停，6/27核心景区恢复","低-中","高","高","每天查海西州应急/文旅公告，不进封闭区域","再次关停、余震、现场疏散","取消翡翠湖，按官方疏散；不自行进入震区","海西州应急/文旅、110/120","A-DCD-CLOSE、A-DCD-REOPEN","2026-07-31"],
  ["D5","G315 U型公路","违法停车/交通事故","不是景区，官方明确严禁随意停车、逗留、横穿拍照","高","极高","极高","从主计划删除U型公路；只正常行车","导航仍引导或看到网红聚集","不停靠、不跟随人群；交警管制立即服从","110/当地交警","S7、S8、S9、S10","2026-07-31"],
  ["D5","大柴旦—敦煌","疲劳驾驶","原路线含U型公路会达8.5-10.5h并回折","高","极高","极高","取消U型公路；3司机1.5-2h轮换；阿克塞刚性休息","任一司机困倦/反应迟缓","就近正规城镇住宿，不硬赶","122/110/租车救援","S7-S14","2026-07-31"],
  ["D5","当金山/隧道","长下坡/照明/施工","官方日报列隧道停电及多处占道处置","中","高","高","减速、开灯、禁空挡、保持车距","制动异味/警示灯/低能见度","进入避险区或安全地停车，呼叫救援","12328/122","S1、S12、S14","2026-07-31"],
  ["D6","莫高窟","预约失败","只有上午票才便于安全转场嘉峪关","中-高","高","高","立即查官方常规票；不买黄牛","无上午票或仅下午票","改D6住敦煌并重排D7；不要带着下午票硬赶嘉峪关","400-8333-715","A-MGK-2026、A-MGK-TICKET","2026-07-31"],
  ["D6","莫高窟","降雨/强沙尘停开","官方2026年6月曾因降雨暂停，次日恢复","低-中","高","中-高","前夜和清晨看官方公告/短信","官方暂停检票","按官方退改；用敦煌博物馆等室内备选并调整转场","莫高窟官方客服","A-MGK-RAIN","2026-07-31"],
  ["D7","关城+七彩丹霞","时间冲突/儿童疲劳","双景区+3h驾驶，日程约10-11h","高","中-高","高","关城2.5h封顶，12:00前离开","12:00仍未离开嘉峪关或儿童疲劳","缩短/取消丹霞，不追日落最后班次","景区客服/酒店","行程推断","2026-07-31"],
  ["D8","G227扁都口—峨堡","封路","官方7/30仍列相关段全封闭，旧直线不可走","高","极高","极高","导航强制肃南—祁连—峨堡；打12328","导航推荐旧G227、现场封闭","禁止驶入；按官方绕行/返回张掖","青海12328、甘肃12328、交警","S1、S2、S19","2026-07-31"],
  ["D8","G213九号公路/S302","暴雨/山洪/落石/泥石流","高寒山区地灾敏感，历史有S302桥梁冲毁","中","极高","极高","清晨查天气与地灾预警；肃南二次确认","暴雨预警、落石、交警劝返","原路返回肃南/张掖；严禁穿封闭施工区","12328/110/应急","S1、S4-S6、S16","2026-07-31"],
  ["D8","肃南—祁连","高反/晕车/信号间歇","连续弯坡且平均高海拔，6岁儿童易疲劳","中-高","高","高","备水/清淡食物/呕吐袋；司机轮换；不看屏幕","反复呕吐、头痛、嗜睡、失联风险","在祁连县就医或住宿；不继续硬赶","120/县医院/110","S3-S6","2026-07-31"],
  ["D8","全日","超长驾驶","官方绕行543-597km、纯驾驶8.5-10.5h，超过5h上限","高","极高","极高","推荐拆住祁连并调整返程；不叠加景点","13:30仍未离开祁连或司机疲劳","住祁连；联系租车与航司改签","租车/航司/酒店","S1-S6","2026-07-31"],
  ["全程","偏远路段","油量不足","部分路段补给稀，营业不能远程保证","中","高","高","半箱即补；张掖/肃南/祁连/大柴旦/阿克塞刚性加油","油量不足以覆盖下一可靠城镇+30%余量","返回最近正规站，不赌临时小站","中石油/中石化/租车救援","路线研究","2026-07-31"],
  ["全程","酒店","临时取消/房型不符","实时库存、取消政策、相邻房、供氧均未复现","中","中-高","中","现在锁可取消订单并电话确认","订单变化/酒店无法给相邻房/停车满","切换同城备选；保留截图与通话记录","OTA客服/酒店前台","H-SOURCES","2026-07-31"],
  ["D9","西宁","还车/航班衔接","航班与门店未知；D8可能晚到","中","极高","高","确认返程时刻与门店；航班前3h到还车点","D8晚到、早班机、门店未营业","改住机场/还车点；必要时改签","租车/航司/机场","待核验","2026-07-31"],
].map(([date,place,risk_type,description,probability,impact,risk_level,prevention,trigger,response,contact,source_ids,verified_time])=>({date,place,risk_type,description,probability,impact,risk_level,prevention,trigger,response,contact,source_ids,verified_time}));

const excluded = [
  ["察尔汗盐湖","格尔木","明显偏离既定住宿序列且增加超长驾驶",300,"5-6h","是",3,"增加格尔木住宿并至少多1天时","待核验"],
  ["乌素特水上雅丹","大柴旦以西","远距离扩展，会使D4/D5更加超长",350,"5-7h","是",4,"增加1-2天并在景区附近住宿时","A-DCD-REOPEN"],
  ["黑独山","茫崖方向","远距离、管理边界敏感，不适合主线亲子执行",400,"6h+","是",3,"另做茫崖专线并确认分区管理时","待核验"],
  ["东台吉乃尔湖","G315西段","当前开放与合规进入条件待核验且偏离主线",250,"4h+","是",3,"另做水上雅丹专线时","待核验"],
  ["阳关","敦煌西南","D5长驾/D6莫高窟转场，无时间容量",120,"2h+", "否",4,"敦煌增加1晚时","待核验"],
  ["玉门关/汉长城/雅丹魔鬼城","敦煌西北","往返远、需半天以上，改变D6节奏",200,"4-6h","否",4,"敦煌至少连住2晚时","待核验"],
  ["悬壁长城","嘉峪关","D7双核心景区已饱和",30,"1.5-2h","否",3,"取消七彩丹霞或嘉峪关多住1晚","待核验"],
  ["长城第一墩","嘉峪关","与关城同日会挤压张掖转场",30,"1.5-2h","否",3,"D7仅游嘉峪关时","待核验"],
  ["平山湖大峡谷","张掖","远距离且高体力，不适合D8前叠加",120,"4h+","否",4,"张掖增加1天、儿童体力好时","待核验"],
  ["马蹄寺","肃南","景区支线和石窟游览会令D8无法当日回西宁",80,"3-4h","否",4,"D8住肃南/祁连并增加1天时","待核验"],
  ["卓尔山","祁连","本身值得去，但D8没有时间容量",20,"2.5-3h","否",5,"采用D8住祁连、D9晚返西宁且返程改签","待核验"],
  ["阿咪东索","祁连","需要额外游览时间，D8风险过高",25,"2-3h","否",4,"祁连住1-2晚时","待核验"],
].map(([name,region,reason,extra_km,extra_time,changes_stay,rating,when_to_add,source_ids])=>({name,region,reason,extra_km,extra_time,changes_stay,rating,when_to_add,source_ids}));

const extraSources = [
  ["A-NMC-XN","国家气象中心","官方气象","西宁天气预报","国家气象中心","2026-07-31","2026-07-31","https://www.nmc.cn/publish/forecast/AQH/xining.html","西宁/D1-D2","7/31 08:00预报：8/1中雨18/10℃、8/2小雨22/9℃","官方","A","否","","动态页面，需每日刷新"],
  ["A-NMC-DH","国家气象中心","官方气象","敦煌天气预报","国家气象中心","2026-07-31","2026-07-31","https://www.nmc.cn/publish/forecast/AGS/dunhuang.html","敦煌","8/5多云37/17℃，D5-D6防高温暴晒","官方","A","否","","预报会更新"],
  ["A-NMC-JYG","国家气象中心","官方气象","嘉峪关天气预报","国家气象中心","2026-07-31","2026-07-31","https://www.nmc.cn/publish/forecast/AGS/jiayuguan.html","嘉峪关","8/6多云34/20℃","官方","A","否","","预报会更新"],
  ["A-NMC-ZY","国家气象中心","官方气象","张掖天气预报","国家气象中心","2026-07-30","2026-07-31","https://www.nmc.cn/publish/forecast/AGS/zhangye.html","张掖","截至页面可见时段的张掖高温/天气趋势","官方","A","否","","D7-D8需前1天刷新"],
  ["A-NMC-QL","国家气象中心","官方气象","祁连天气预报","国家气象中心","2026-07-31","2026-07-31","https://www.nmc.cn/publish/forecast/AQH/qilian.html","祁连/D8","截至8/6的低温与降雨趋势；D8尚超出短期时效","官方","A","否","","8/8预报须出发前刷新"],
  ["A-DCD-CLOSE","文化和旅游部","官方转载","大柴旦辖区文旅场所关停","海西州文体旅游广电局/文旅部","2026-06-18","2026-07-31","https://www.mct.gov.cn/whzx/qgwhxxlb/qh/202606/t20260618_966292.htm","大柴旦","6/17地震后全域临时关停","官方","A","否","","与恢复公告构成时间链"],
  ["A-DCD-REOPEN","中新网","权威媒体转官方","青海海西大柴旦景区景点恢复对外开放","海西州文体旅游广电局/中新网","2026-06-28","2026-07-31","https://www.chinanews.com/sh/2026/06-28/10648703.shtml","大柴旦","翡翠湖等核心景区6/27恢复开放","媒体","B","否","","需当天查是否有新管控"],
  ["A-MGK-2026","敦煌研究院","景区官方","2026年莫高窟旅游开放公告","敦煌研究院","2026-03-30","2026-07-31","https://www.dunhuangcaves.org/info/1020/7498.htm","莫高窟","旺季时段、常规/应急限额、实名预约、停车与天气停开规则","官方","A","否","","官方页面偶发502，搜索索引可读取全文"],
  ["A-MGK-TICKET","敦煌研究院","景区官方","关于规范莫高窟门票销售秩序的声明","敦煌研究院","2026-07-18","2026-07-31","https://www.dha.ac.cn/info/1018/7786.htm","莫高窟","仅官方小程序/官网售票，第三方代售均非授权","官方","A","否","","强时效"],
  ["A-MGK-DETAIL","敦煌研究院","景区官方","莫高窟参观信息","敦煌研究院","2026","2026-07-31","https://www.dunhuangcaves.org/skxl/mgk.htm","莫高窟","票价与儿童优惠：6周岁含至18周岁优惠票","官方","A","否","","按孩子实际生日和证件确认"],
  ["A-ZY-PRICE","张掖市发展和改革委员会","政府","关于调整张掖七彩丹霞旅游景区门票价格政策解读","张掖市发展改革委","2025-07-11","2026-07-31","https://www.zhangye.gov.cn/fgw/dzdt/tzgg/202507/t20250711_1426087.html","七彩丹霞","首道门票70元，自2026-01-05执行；优惠按国家省市政策","官方","A","否","","观光车费用另核"],
  ["B-ZY-HOURS","每日甘肃网","权威媒体转景区","张掖七彩丹霞调整开闭园时间","张掖七彩丹霞景区/新甘肃","2026-04-17","2026-07-31","https://gansu.gansudaily.com.cn/system/2026/04/17/031354778.shtml","七彩丹霞","4/28-8/31 05:30-19:00；深度游18:00截止","媒体","B","否","","出发前仍查官方公众号"],
  ["A-NHC","国家卫生健康委员会","政府/健康","2025年7月23日新闻发布会文字实录","国家卫健委","2025-07-23","2026-07-31","https://www.nhc.gov.cn/xcs/c100122/202507/7dfe2bbc60604ed2bd15bec34f7ada64.shtml","高原路段","一般海拔2500m以上视为高原；高原旅行需预防，药物需医生指导","官方","A","否","","不替代个体医疗建议"],
  ["A-G315-SAFE","青海省交通运输厅","政府交通","全省交通运输部门保障公路安全畅通","青海省交通运输厅","2020-08-17","2026-07-31","https://jtyst.qinghai.gov.cn/jtyst/2020-08/17/article_2022121502221971965.html","G315 U型公路","整治行车道停车、上路拍照等行为","官方","A","否","","安全规则长期有效"],
  ["B-G315-2024","中新网青海","媒体转官方","青海发布告知书 禁止在网红U型公路逗留拍照","海西州文旅/交警","2024-07-12","2026-07-31","https://www.qh.chinanews.com.cn/wy/news/2024/0712/127198.html","G315","严禁G315两侧随意停车、逗留、拍照打卡","媒体","B","否","","与交通厅信息交叉"],
];
const routeSources = route.sources.map((s) => ({
  id: s.id, platform: s.org, source_type: /交通|路网|政府|公安|公路/.test(s.org) ? "官方交通/政府" : "媒体/用户",
  title: s.title, author: s.org, published: s.date, accessed: s.accessed, url: s.url,
  places: "青甘环线路段", supports: s.supported_claims.join("；"), category: s.grade === "A" ? "官方" : s.grade === "B" ? "媒体" : "用户内容",
  grade: s.grade, conflict: s.id === "S17" ? "是" : "否", conflict_note: s.id === "S17" ? "网络称暂缓封路，与7/30官方日报冲突" : "", notes: "",
}));
const hotelSources = hotelResearch.source_catalog.map((s) => ({
  id: `H-${s.id}`, platform: new URL(s.url).hostname, source_type: s.source_type, title: s.title,
  author: s.source_type, published: "页面持续更新", accessed: s.accessed, url: s.url, places: "住宿候选",
  supports: "酒店设施、位置或近期点评线索；实时价与取消政策不由此确定", category: /官方/.test(s.source_type) ? "官方" : "OTA",
  grade: s.credibility >= 85 ? "B" : "C", conflict: "否", conflict_note: "", notes: "需按具体房型与订单页复核",
}));
const sources = [
  ...routeSources,
  ...hotelSources,
  ...extraSources.map(([id,platform,source_type,title,author,published,accessed,url,places,supports,category,grade,conflict,conflict_note,notes])=>({id,platform,source_type,title,author,published,accessed,url,places,supports,category,grade,conflict,conflict_note,notes})),
];
if (attractionResearch?.sources?.length) {
  for (const s of attractionResearch.sources) {
    const attractionSourceType = s.source_type ?? s.type ?? "景点研究";
    const attractionPlatform = s.platform ?? s.publisher ?? s.org ?? new URL(s.url).hostname;
    sources.push({
      id: s.id ? `AT-${s.id}` : `AT-${sources.length+1}`, platform: attractionPlatform,
      source_type: attractionSourceType, title: s.title, author: s.author ?? s.publisher ?? s.org ?? "待核验",
      published: s.date ?? s.published ?? "待核验", accessed: s.accessed ?? lastUpdated, url: s.url,
      places: s.places ?? "沿线景点", supports: Array.isArray(s.supported_claims) ? s.supported_claims.join("；") : (s.supports ?? "景点信息"),
      category: s.category ?? (/官方|政府|景区/.test(`${attractionSourceType}${attractionPlatform}`) ? "官方" : /OTA/.test(attractionSourceType) ? "OTA" : "媒体/用户内容"),
      grade: s.grade ?? (s.credibility >= 90 ? "A" : s.credibility >= 75 ? "B" : "C"),
      conflict: s.conflict ? "是" : "否", conflict_note: s.conflict_note ?? "", notes: s.notes ?? "",
    });
  }
}

const openItems = [
  ["D8当天道路是否仍按官方绕行","D8","G227/G213/S302/G0611","7/30官方仍列G227相关段封闭；指定小车绕行","临时管制、暴雨和现场施工可变化","2026-08-08 05:30","青海/甘肃12328、官方路况、交警、收费站、高德+百度","确认可行才进山；否则返回张掖或改走全高速/调整返程","冲突待核实"],
  ["D8高德与百度完整多途经点结果","D8","张掖—肃南—祁连—峨堡—西宁","官方节点明确，规划值543-597km/8.5-10.5h","未取得可复核动态地图截图","2026-08-08 05:30","两家地图完整途经点、开启实时路况并截图","记录距离、纯驾驶时间、拥堵和封路；差异并列","待核验"],
  ["是否接受D8拆住祁连并改签","D8-D9","祁连/西宁","拆分可更接近5h驾驶上限","涉及返程、还车和新住宿授权","2026-07-31","家庭、租车公司、航司/铁路","如接受立即改酒店与返程；不接受则按极高风险方案执行","待人工决策"],
  ["D5是否删除G315 U型公路","D5","大柴旦—敦煌","原顺序会结构性回折到600-680km/8.5-10.5h","基础路线要求保留，但与安全和5h上限冲突","2026-08-04 20:00","双地图+家庭确认","建议删除；如坚持只正常行车经过，严禁停车拍照","冲突待核实"],
  ["莫高窟8月6日上午票","D6","莫高窟","已在售票窗口，仅官方渠道有效","未读取用户订单/实时库存","2026-07-31","莫高窟参观预约网小程序/官网","有上午票按A案；只有下午票则D6继续住敦煌并重排D7","待人工确认"],
  ["茶卡盐湖/青海湖/翡翠湖实时开放和票务","D2-D4","各景区","翡翠湖6/27恢复；其他以官方运营为准","动态库存与天气可变","每日出发前","景区官方公众号/小程序/电话","关闭则启用低强度备选，不到非官方入口","待核验"],
  ["全程酒店两间房实时价与库存","D1-D8","7个住宿城市","已列21家候选","公开页无法复现2026-08两间房含税实时价","2026-07-31","OTA下单页+酒店电话","同时锁2间；确认相邻、无烟、停车、电梯、空调、早餐、取消","待人工确认"],
  ["酒店取消政策/早餐打包/供氧房型","D1-D8","各酒店","均随具体价包和房型变化","酒店级描述不能代替订单条款","下单前","订单页+酒店电话录音/备注","把确认结果写入订单备注；不符就换备选","待核验"],
  ["取车/还车门店与返程时刻","D1/D9","西宁","尚未提供","决定D1/D9距离和安全缓冲","2026-07-31","租车订单、航班/车次订单","补齐后重算；航班前至少3h到还车点","信息缺口"],
  ["8月8日祁连/九号公路天气与地灾预警","D8","肃南—祁连—峨堡","当前短期预报尚未完整覆盖8/8","山区预报时效短","2026-08-08 05:30","国家气象中心、青海气象、应急/自然资源预警","有暴雨/地灾预警则不进山","待核验"],
  ["G0611施工/隧道照明动态","D8","峨堡—西宁","7/30日报列多处施工和部分隧道停电","每日变化","2026-08-08 12:00","青海交通厅路况、12328","增加机动时间；必要时祁连住宿","待核验"],
  ["6岁儿童各景区优惠边界","D2-D7","各景区","莫高窟已核：满6周岁购优惠票；其他待订单","政策按生日/证件/身高或年龄不同","购票前","各景区官方票务","按证件选择，不用成人经验推断","待核验"],
  ["租车合同是否允许D8官方绕行","D8","青甘跨省山区","路线为铺装官方道路","个别租车公司有地区限制/救援边界","取车前","租车公司书面确认","不允许则更换车行/路线，不隐瞒","待人工确认"],
  ["儿童安全座椅/增高垫配置","全程","车辆","6岁儿童必须有适龄约束系统","租车库存和儿童身高体重未知","取车前","租车公司/自带设备","不合适不出发；按身高体重和说明书安装","待人工确认"],
].map(([item,date,place,known,uncertainty,latest_check,channel,action,status])=>({item,date,place,known,uncertainty,latest_check,channel,action,status}));

const finalData = {
  last_updated: "2026-07-31 11:30 Asia/Shanghai",
  overview, timeline, attractions, segments, hotels, bookings, risks, excluded, sources, open_items: openItems,
};
await fs.writeFile(path.join(baseDir, "final_data.json"), JSON.stringify(finalData, null, 2), "utf8");

const rawRows = [];
for (const [dataset, rows] of Object.entries(finalData)) {
  if (!Array.isArray(rows)) continue;
  rows.forEach((row, i) => rawRows.push({
    dataset, row_number: i + 1, json: JSON.stringify(row),
  }));
}
const csvEscape = (v) => `"${String(v).replaceAll('"', '""')}"`;
const rawCsv = [
  ["dataset", "row_number", "json"].map(csvEscape).join(","),
  ...rawRows.map((r) => [r.dataset, r.row_number, r.json].map(csvEscape).join(",")),
].join("\n");
await fs.writeFile(path.join(baseDir, "2026青甘大环线亲子自驾游_原始资料.csv"), rawCsv, "utf8");
console.log(JSON.stringify(Object.fromEntries(Object.entries(finalData).filter(([,v])=>Array.isArray(v)).map(([k,v])=>[k,v.length]))));
