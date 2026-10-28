module.exports = class ViewOnlyProvider {
  id() { return 'nocodb-imported-results-view-only'; }
  async callApi() {
    return { error: '这是已完成记录的本地查看配置。重新评测请使用受控运行器；本provider不读取密钥、不发送模型请求。' };
  }
};
