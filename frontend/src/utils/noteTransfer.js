import { marked } from 'marked'
import { content } from '../personal/content'
import { isNative,nativeStore } from '../personal/platform'

const MAX_NOTE_SIZE=8*1024*1024
const CSP="default-src 'none'; img-src data:; style-src 'unsafe-inline'"
const printStyle='body{max-width:760px;margin:2rem auto;padding:0 1rem;font:16px/1.6 system-ui,sans-serif;color:#202830;overflow-wrap:anywhere}img{max-width:100%;height:auto}pre{white-space:pre-wrap}table{border-collapse:collapse}th,td{border:1px solid #bbb;padding:.3rem} @page{margin:16mm} @media print{body{max-width:none;margin:0;padding:0}}'

function inertHtml(value) {
  const template=document.createElement('template')
  template.innerHTML=value
  const title=template.content.querySelector('title')?.textContent.trim()
  for(const element of template.content.querySelectorAll('title,script,style,link,meta,base,object,embed,video,audio,source,iframe,form')) element.remove()
  for(const image of template.content.querySelectorAll('img')) {
    image.removeAttribute('srcset')
    if(!/^data:image\/(png|jpe?g|gif|webp);base64,/i.test(image.getAttribute('src'))) image.remove()
  }
  return {title,html:template.innerHTML}
}

export async function readNoteFile(file) {
  if(file.size>MAX_NOTE_SIZE) throw new Error('笔记文件不能超过 8MB')
  const format=file.name.match(/\.(md|markdown|html?)$/i)?.[1].toLowerCase()
  if(!format) throw new Error('请选择 Markdown 或 HTML 文件')
  const raw=await file.text()
  const parsed=inertHtml(format.startsWith('m') ? marked.parse(raw,{gfm:true,breaks:true}) : raw)
  const body=document.createElement('template')
  body.innerHTML=parsed.html
  const first=body.content.firstElementChild
  const heading=first?.localName==='h1' ? first.textContent.trim() : ''
  const title=(parsed.title || heading || file.name.replace(/\.[^.]+$/,'')).trim().slice(0,200)
  if(heading && (!parsed.title || parsed.title===heading)) first.remove()
  if(!title) throw new Error('文件缺少可用的笔记标题')
  const draft=content.normalize(body.innerHTML,'')
  if(!draft.content_md && !draft.content_html.includes('<img')) throw new Error('文件没有可导入的正文')
  return {title,...draft}
}

function htmlEscaped(value) {
  const element=document.createElement('span')
  element.textContent=value
  return element.innerHTML
}

function bodyHtml(note) {
  return content.normalize(inertHtml(note.content_html).html,'').content_html
}

function htmlDocument(note, body) {
  const title=htmlEscaped(note.title)
  return '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="'+CSP+'"><title>'+title+'</title><style>'+printStyle+'</style></head><body><h1>'+title+'</h1>'+body+'</body></html>'
}

const escapeMarkdown=value => value.split(/(\[\[[^\[\]\r\n]{1,200}\]\])/gu)
  .map((part,index) => index%2 ? part : part.replace(/[\\`*_{}\[\]<>#|~]/g,'\\$&')).join('')
const destination=value => '<'+value.replace(/[<>\n\r ]/g,character => encodeURIComponent(character))+'>'

function markdownBody(html) {
  const template=document.createElement('template')
  template.innerHTML=html
  const children=node => [...node.childNodes].map(render).join('')
  function render(node) {
    if(node.nodeType===Node.TEXT_NODE) return escapeMarkdown(node.textContent)
    if(node.nodeType!==Node.ELEMENT_NODE) return ''
    const tag=node.localName, value=children(node)
    if(/^h[1-6]$/.test(tag)) return '\n\n'+'#'.repeat(Number(tag[1]))+' '+value.trim()+'\n\n'
    switch(tag) {
      case 'p': case 'div': return '\n\n'+value.trim()+'\n\n'
      case 'br': return '  \n'
      case 'strong': case 'b': return '**'+value+'**'
      case 'em': case 'i': return '*'+value+'*'
      case 's': case 'del': return '~~'+value+'~~'
      case 'code': {
        const code=node.textContent, marks='`'.repeat(Math.max(0,...[...code.matchAll(/`+/g)].map(match => match[0].length))+1)
        const padding=/^`|`$|^ .* $/.test(code) ? ' ' : ''
        return marks+padding+code+padding+marks
      }
      case 'pre': {
        const code=node.textContent
        const fence='`'.repeat(Math.max(2,...[...code.matchAll(/`+/g)].map(match => match[0].length))+1)
        return '\n\n'+fence+'\n'+code.replace(/\n$/,'')+'\n'+fence+'\n\n'
      }
      case 'blockquote': return '\n\n'+value.trim().split('\n').map(line => '> '+line).join('\n')+'\n\n'
      case 'ol': case 'ul': return '\n\n'+[...node.children].map((item,index) => {
        const ordered=(item.getAttribute('data-list') ?? (tag==='ol' ? 'ordered' : 'bullet'))==='ordered'
        const marker=ordered ? (index+Number(node.getAttribute('start') || 1))+'. ' : '- '
        return marker+children(item).trim().replace(/\n/g,'\n'+' '.repeat(marker.length))
      }).join('\n')+'\n\n'
      case 'a': return node.hasAttribute('href') ? '['+value+']('+destination(node.getAttribute('href'))+')' : value
      case 'img': return '!['+escapeMarkdown(node.getAttribute('alt') || '')+']('+destination(node.getAttribute('src'))+')'
      case 'u': case 'table': return node.outerHTML
      default: return value
    }
  }
  return children(template.content).trim()
}

function fileName(title,extension) {
  return (title.replace(/[<>:"/\\|?*\u0000-\u001f]/g,'_').trim().replace(/[. ]+$/g,'').slice(0,80) || '智汇笔记')+'.'+extension
}

function printInBrowser(html) {
  return new Promise((resolve,reject) => {
    const frame=document.createElement('iframe')
    frame.style.cssText='position:fixed;bottom:0;right:0;width:1px;height:1px;border:0'
    frame.title='打印笔记'
    frame.onload=() => {
      try {
        frame.contentWindow.addEventListener('afterprint',() => frame.remove(),{once:true})
        frame.contentWindow.focus()
        frame.contentWindow.print()
        resolve(true)
      } catch(e) { frame.remove();reject(e) }
    }
    frame.srcdoc=html
    document.body.append(frame)
  })
}

export async function exportNote(note,format) {
  if(!note.title.trim()) throw new Error('请先填写笔记标题')
  const body=bodyHtml(note)
  const source=format==='md' ? '# '+escapeMarkdown(note.title)+'\n\n'+markdownBody(body)+'\n' : htmlDocument(note,body)
  const name=fileName(note.title,format)
  if(format==='pdf') {
    if(isNative) await nativeStore.printNote({html:source,fileName:name})
    else await printInBrowser(source)
    return true
  }
  if(isNative) return !(await nativeStore.exportNote({text:source,fileName:name})).cancelled
  const url=URL.createObjectURL(new Blob([source],{type:format==='md' ? 'text/markdown;charset=utf-8' : 'text/html;charset=utf-8'}))
  const link=document.createElement('a')
  link.href=url;link.download=name;link.click()
  setTimeout(() => URL.revokeObjectURL(url),1000)
  return true
}
