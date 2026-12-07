export const statusLabels={
  waiting:'等待执行',running:'执行中',retrying:'正在重试',success:'成功',failed:'失败',
  partial:'部分完成',paused:'等待用户选择',skipped:'已跳过',stopped:'已停止',
};

export function runFeedback(run) {
  const heading={
    running:'正在执行方案',success:'应用交付完成',paused:'执行待确认',
  }[run.status]??'应用执行结果';
  const message=run.status==='partial'?'部分任务未完成。可展开执行记录查看原因，已创建的资源会保留。':null;
  return {
    heading,status:run.status,statusLabel:statusLabels[run.status],message,
    tasks:run.tasks.map(({id,label,status,error})=>({id,label,status,error})),
  };
}
