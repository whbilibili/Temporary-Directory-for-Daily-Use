module.exports=class OfflineProvider { id(){return 'offline-material-only';} async callApi(prompt){return {error:'未接入真实agent runner；仅有离线材料，禁止生成质量分数。', metadata:{evaluated:false}};} };
