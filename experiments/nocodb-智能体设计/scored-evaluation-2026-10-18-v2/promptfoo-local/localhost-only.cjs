// 当前Promptfoo CLI未提供host参数；仅为本查看器端口指定回环地址。
const net = require('node:net');
const original = net.Server.prototype.listen;
net.Server.prototype.listen = function (...args) {
  if (typeof args[0] === 'number' && args[0] === Number(process.env.NOCO_VIEW_PORT)) {
    return original.call(this, { port: args[0], host: '127.0.0.1' }, ...args.slice(1));
  }
  return original.apply(this, args);
};
