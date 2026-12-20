// Resize before persistence; never keep original EXIF or a multi-megapixel bitmap.
export async function prepareProfileImage(file,avatar=false,background='#f3f8f5') {
  if(!file||!['image/png','image/jpeg','image/webp'].includes(file.type))throw new Error('请选择PNG、JPEG或WebP图片')
  if(file.size>10*1024*1024)throw new Error('原始图片不能超过10MB')
  let bitmap
  try {bitmap=await createImageBitmap(file,{resizeWidth:avatar?384:1280,resizeQuality:'high',imageOrientation:'from-image'})}catch{throw new Error('图片无法读取，请换一张图片')}
  try {
    if(bitmap.width*bitmap.height>6*1024*1024)throw new Error('图片过长，请先裁剪后再导入')
    const canvas=document.createElement('canvas'),context=canvas.getContext('2d')
    if(avatar){canvas.width=canvas.height=256;context.fillStyle=background;context.fillRect(0,0,256,256);const side=Math.min(bitmap.width,bitmap.height);context.drawImage(bitmap,(bitmap.width-side)/2,(bitmap.height-side)/2,side,side,0,0,256,256)}
    else {const scale=Math.min(1,1280/bitmap.width,960/bitmap.height);canvas.width=Math.round(bitmap.width*scale);canvas.height=Math.round(bitmap.height*scale);context.fillStyle=background;context.fillRect(0,0,canvas.width,canvas.height);context.drawImage(bitmap,0,0,canvas.width,canvas.height)}
    let result=canvas.toDataURL('image/jpeg',.84)
    if(result.length>(avatar?160*1024:1024*1024))result=canvas.toDataURL('image/jpeg',.64)
    if(result.length>(avatar?160*1024:1024*1024))throw new Error('图片处理后仍过大，请选择内容更简单的图片')
    return result
  }finally{bitmap.close()}
}
