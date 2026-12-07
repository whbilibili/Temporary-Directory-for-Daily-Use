// Evidence about the current adapter, not properties inferred from tool descriptions.
export const fieldRepairPolicy=Object.freeze({
  allowed:Object.freeze([]),
  reason:'field-create-not-atomic',
  nextStep:'请人工核对字段目录和权限。当前连接无法保证并发补建不重复；如需变更，请重新生成并确认方案。'
});

export function classifyFieldAbsence(result,rows,field){
  const same=rows.filter(row=>(row.title??row.name)===field.title);
  if(same.length){
    return same.some(row=>(row.type??row.uidt)&&
      (row.type??row.uidt)!==field.type)?'conflict':'insufficient';
  }
  const page=result?.pageInfo;
  const ids=rows.map(row=>row.id??row.Id);
  const complete=Array.isArray(result?.list)&&Number.isSafeInteger(page?.totalRows)&&
    page.totalRows===rows.length&&page.isFirstPage===true&&page.isLastPage===true&&
    ids.every(Boolean)&&new Set(ids).size===rows.length&&rows.every(row=>Boolean(row.title??row.name));
  return complete?'confirmed-missing':'insufficient';
}

export function readFailure(error){
  const status=error?.status??error?.statusCode??error?.response?.status??error?.code;
  if([401,403].includes(status)||/unauthori[sz]ed|forbidden|permission denied|无权|权限不足|\b40[13]\b/i.test(error?.message??''))return 'permission';
  if([502,503,504].includes(status)||['ETIMEDOUT','ECONNRESET','EAI_AGAIN','UND_ERR_CONNECT_TIMEOUT'].includes(error?.cause?.code??error?.code)||error?.name==='TimeoutError')return 'transient';
  return 'insufficient';
}
