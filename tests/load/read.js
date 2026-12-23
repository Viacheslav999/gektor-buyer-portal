import http from 'k6/http'
import {check,sleep} from 'k6'
const base=__ENV.BASE||'http://127.0.0.1:8080'
if(!/^http:\/\/(127\.0\.0\.1|localhost):\d+$/.test(base))throw Error('Local test only')
export const options={vus:2,duration:'30s',summaryTrendStats:['avg','med','p(95)','p(99)'],thresholds:{http_req_failed:['rate<0.01'],checks:['rate>0.99']}}
export default function(){
 const cookie=__ENV.ACCESS
 const paths=cookie?['demo/order','orders','orders/853933']:['demo/order']
 for(const path of paths){
  const res=http.get(base+'/api/v1/'+path,{cookies:cookie?{access:cookie}:{},redirects:0})
  check(res,{valid:r=>r.status===200&&(path==='orders'?r.json().length>0:r.json('totalKopecks')===13178600)})
 }
 sleep(0.25)
}
