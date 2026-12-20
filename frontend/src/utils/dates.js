const chinaDate = new Intl.DateTimeFormat('en-CA', {timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit'})
export const today = (date=new Date()) => chinaDate.format(date)
