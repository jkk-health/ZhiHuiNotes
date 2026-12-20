// Preferences are a shared JSON contract. Only bounded raster data is accepted.
export const avatarPresets=['cloud','cat','bunny','flower']
export const backgroundPresets=['mint','peach','blue','plain']
export const themes=['light','dark','eye','system']
export function defaultPreferences() {return {version:1,displayName:'',avatar:{preset:'cloud',color:'#c7e8d6',background:'#edf5ef',image:''},background:{preset:'mint',image:'',opacity:.24},theme:'light',effects:'auto',compact:true}}
const fail=message=>{throw new Error(message)}
function object(value,keys,label) {if(!value || typeof value!=='object' || Array.isArray(value) || Object.keys(value).some(key=>!keys.includes(key)) || keys.some(key=>!(key in value)))fail(label+'格式无效')}
function choice(value,list,label) {if(!list.includes(value))fail(label+'无效');return value}
function color(value) {if(typeof value!=='string'||!/^#[0-9a-f]{6}$/i.test(value))fail('头像颜色格式无效');return value.toLowerCase()}
function image(value,max) {
  if(value==='')return ''
  if(typeof value!=='string'||value.length>max)fail('图片过大')
  const match=/^data:image\/(png|jpeg|webp);base64,([A-Za-z0-9+/]+={0,2})$/.exec(value)
  if(!match||match[2].length%4)fail('只支持PNG、JPEG或WebP图片')
  let decoded
  try {decoded=atob(match[2])} catch {fail('图片数据无效')}
  const head=[...decoded.slice(0,12)].map(c=>c.charCodeAt(0))
  if(match[1]==='png'&&(head.length<8||!head.slice(0,8).every((v,i)=>v===[137,80,78,71,13,10,26,10][i])))fail('PNG图片数据无效')
  if(match[1]==='jpeg'&&!(head[0]===255&&head[1]===216&&head[2]===255))fail('JPEG图片数据无效')
  if(match[1]==='webp'&&!(decoded.startsWith('RIFF')&&decoded.slice(8,12)==='WEBP'))fail('WebP图片数据无效')
  return value
}
export function validatePreferences(value) {
  object(value,['version','displayName','avatar','background','theme','effects','compact'],'个性化设置')
  if(value.version!==1||typeof value.displayName!=='string'||value.displayName.length>24||/[\u0000-\u001f\u007f]/.test(value.displayName))fail('昵称最多24个字符')
  object(value.avatar,['preset','color','background','image'],'头像');object(value.background,['preset','image','opacity'],'背景')
  if(typeof value.background.opacity!=='number'||!Number.isFinite(value.background.opacity)||value.background.opacity<0||value.background.opacity>.45)fail('背景透明度无效')
  if(typeof value.compact!=='boolean')fail('紧凑模式无效')
  return {version:1,displayName:value.displayName.trim(),avatar:{preset:choice(value.avatar.preset,avatarPresets,'头像'),color:color(value.avatar.color),background:color(value.avatar.background),image:image(value.avatar.image,160*1024)},background:{preset:choice(value.background.preset,backgroundPresets,'背景'),image:image(value.background.image,1024*1024),opacity:value.background.opacity},theme:choice(value.theme,themes,'主题'),effects:choice(value.effects,['auto','glass','lite'],'效果'),compact:value.compact}
}
