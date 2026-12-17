#!/bin/bash
# Ejecutar en directorio vacío con este script como usuario 1000
set -eu
umask 077
test ! -e wordpress
for i in https://wordpress.org/latest.zip https://downloads.wordpress.org/plugin/{woocommerce,tutor}.latest-stable.zip https://developers.flow.cl/assets/files/flowpayment-woo-8_3.0.10-8215abcaec879203b0ab812c92a126d7.zip; do curl -fsSLO "$i"; done
unzip -q latest.zip
for i in woo*zip tutor*zip flow*zip;do unzip -q "$i" -d wordpress/wp-content/plugins;done
docker network create --internal idg226
docker run -d --name wp226 --network idg226 -u 1000:1000 -v "$PWD:/lab" -w /lab/wordpress wordpress:cli sleep infinity
docker run -d --network idg226 --name db226 -e MARIADB_RANDOM_ROOT_PASSWORD=yes -e MARIADB_DATABASE=lab -e MARIADB_USER=lab -e MARIADB_PASSWORD=local226 mariadb:11.4
until docker exec db226 mariadb -ulab -plocal226 lab -e 'select 1' >/dev/null 2>&1; do sleep 2; done
cat >install.sh <<'END_FILE'
set -e
wp(){ php -d memory_limit=768M /usr/local/bin/wp "$@"; }
wp config create --dbhost=db226 --dbname=lab --dbuser=lab --dbpass=local226 --skip-salts --skip-check
for key in AUTH_KEY SECURE_AUTH_KEY LOGGED_IN_KEY NONCE_KEY AUTH_SALT SECURE_AUTH_SALT LOGGED_IN_SALT NONCE_SALT; do wp config set "$key" "$(head -c 32 /dev/urandom|base64)"; done >/dev/null
wp core install --url=http://127.0.0.1:8226 --title=Laboratorio --admin_user=pruebas --admin_password="$(head -c 32 /dev/urandom|base64)" --admin_email=test@example.invalid --skip-email
wp option update blog_public 0
wp option update woocommerce_currency CLP
wp plugin activate woocommerce tutor
wp option patch update tutor_option monetize_by wc || wp option update tutor_option '{"monetize_by":"wc"}' --format=json
wp plugin list --skip-update-check
wp option update woocommerce_flowpayment_settings '{"mode":"TEST","enabled":"yes"}' --format=json
wp plugin activate flowpaymentfl
wp option update woocommerce_downloads_require_login yes
wp option update woocommerce_file_download_method force
END_FILE
cat >router.php <<'END_FILE'
<?php
// Servidor interno de pruebas, solo se admite el controlador de WordPress.
if(parse_url($_SERVER['REQUEST_URI'],PHP_URL_PATH)!=='/'){http_response_code(403);exit;}
require __DIR__.'/wordpress/index.php';
END_FILE
cat >http.php <<'END_FILE'
<?php
function probe226($url,$cookie=''){
$h=curl_init($url);
curl_setopt_array($h,[CURLOPT_RETURNTRANSFER=>true,CURLOPT_COOKIE=>$cookie,CURLOPT_TIMEOUT=>8]);
$content=curl_exec($h);
echo curl_getinfo($h,CURLINFO_HTTP_CODE).' material='.(int)str_starts_with((string)$content,'Material ficticio')."\n";
}
END_FILE
cat >test.php <<'END_FILE'
<?php
require "/lab/http.php";
if(home_url()!=='http://127.0.0.1:8226'||get_woocommerce_currency()!=='CLP'||WC()->payment_gateways()->payment_gateways()['flowpayment']->get_option('mode')!=='TEST') throw new Exception('Entorno incorrecto');
$uid=wp_create_user('alumno',wp_generate_password(32),'alumno@example.invalid');
if(is_wp_error($uid)) throw new Exception('Usar laboratorio nuevo');
wp_set_current_user($uid);
$c=wp_insert_post(['post_type'=>'courses','post_title'=>'Costos ficticios','post_status'=>'publish','post_author'=>1]);
foreach(['Libro digital','Kit profesional','Curso asincrónico','Licencia institucional'] as $i=>$name){
$p=new WC_Product_Simple();
$p->set_name("DEMO $name");
$p->set_regular_price(1000*($i+1));
$p->set_virtual(true);
if($i<2){
$file="/lab/wordpress/wp-content/uploads/woocommerce_uploads/demo$i.txt";
file_put_contents($file,"Material ficticio $name");
$d=new WC_Product_Download();
$d->set_id(wp_generate_uuid4());
$d->set_name($name);
$d->set_file($file);
$p->set_downloadable(true);
$p->set_downloads([$d]);
$p->set_download_limit(2);
}
$id=$p->save();
if($i===2){
update_post_meta($c,'_tutor_course_product_id',$id);
update_post_meta($c,'_tutor_course_price_type','paid');
update_post_meta($id,'_tutor_product','yes');
}
$o=wc_create_order(['customer_id'=>$uid]);
$o->set_billing_email('alumno@example.invalid');
$o->save();
$o->add_product($p);
$o->calculate_totals();
echo "$name #$id pedido ".$o->get_id()." CLP ".$o->get_total()."\n";
$state=function()use($o,$uid,$c){
global $wpdb;
$x=wc_get_order($o->get_id());
echo $x->get_status().' descargas='.count(wc_get_customer_available_downloads($uid)).' curso='.(int)(bool)$wpdb->get_var("SELECT ID FROM wp_posts WHERE post_type='tutor_enrolled' AND post_parent=$c AND post_author=$uid AND post_status='completed'").' devuelto='.$x->get_total_refunded()."\n";
};
$state();
if($i===3){$o->update_status('cancelled');$state();continue;}
$o->payment_complete("SIM-$id");
$o=wc_get_order($o->get_id());
if($o->has_status('processing'))$o->update_status('completed');
$state();
if($i<2){$url=wc_get_customer_available_downloads($uid)[0]["download_url"];$cookie=LOGGED_IN_COOKIE."=".wp_generate_auth_cookie($uid,time()+600,"logged_in");probe226(home_url("/wp-content/uploads/woocommerce_uploads/demo$i.txt"));probe226($url);probe226($url,$cookie);}
if($i===2){update_option('demo_course',$c);passthru('php -d memory_limit=768M /usr/local/bin/wp eval-file /lab/quiz.php');}
$r=wc_create_refund(['order_id'=>$o->get_id(),'amount'=>$o->get_total(),'refund_payment'=>false,'reason'=>'Simulación']);
if(is_wp_error($r))throw new Exception($r->get_error_message());
if($i<2)probe226($url,$cookie);
$state();
}
END_FILE
cat >quiz.php <<'END_FILE'
<?php
global $wpdb;
$c=(int)get_option('demo_course');
$uid=get_user_by('login','alumno')->ID;
wp_set_current_user($uid);
if(!tutor_utils()->is_enrolled($c,$uid))throw new Exception('Sin acceso');
echo "Acceso Tutor confirmado\n";
$topic=wp_insert_post(['post_type'=>'topics','post_parent'=>$c,'post_title'=>'Unidad','post_status'=>'publish']);
$q=wp_insert_post(['post_type'=>'tutor_quiz','post_parent'=>$topic,'post_title'=>'Evaluación','post_status'=>'publish']);
update_post_meta($q,'tutor_quiz_option',['passing_grade'=>100]);
$wpdb->insert('wp_tutor_quiz_questions',['quiz_id'=>$q,'question_title'=>'¿Dos unidades de $500 suman $1000?','question_type'=>'true_false','question_mark'=>1]);
$id=$wpdb->insert_id;
foreach(['Falso','Verdadero'] as $ok=>$label)$wpdb->insert('wp_tutor_quiz_question_answers',['belongs_question_id'=>$id,'answer_title'=>$label,'is_correct'=>$ok]);
$answer=$wpdb->insert_id;
$a=TUTOR\Quiz::quiz_attempt($c,$q,$uid);
$attempt=$wpdb->get_row("SELECT * FROM wp_tutor_quiz_attempts WHERE attempt_id=$a");
TUTOR\Quiz::manage_attempt_answers([$a=>['quiz_question_ids'=>[$id],'quiz_question'=>[$id=>$answer]]],$attempt,$a,$c,$uid);
print_r($wpdb->get_row("SELECT attempt_id,earned_marks,total_marks,attempt_status FROM wp_tutor_quiz_attempts WHERE attempt_id=$a"));
END_FILE
cat >backup.sh <<'END_FILE'
set -eu
umask 077
docker exec db226 mariadb-dump -ulab -plocal226 --single-transaction lab >final.sql
tar czf files.tgz wordpress
mkdir -p restore
tar xzf files.tgz -C restore
diff -qr wordpress restore/wordpress
docker run -d --name restore226 --network none -e MARIADB_RANDOM_ROOT_PASSWORD=yes -e MARIADB_DATABASE=lab -e MARIADB_USER=lab -e MARIADB_PASSWORD=local226 mariadb:11.4 >/dev/null
until docker exec restore226 mariadb -ulab -plocal226 lab -e 'select 1' >/dev/null 2>&1; do sleep 2; done
docker exec -i restore226 mariadb -ulab -plocal226 lab <final.sql
for db in db226 restore226; do
docker exec "$db" mariadb -ulab -plocal226 lab -e "select id,status,total_amount,currency,transaction_id from wp_wc_orders order by id;select post_status from wp_posts where post_type='tutor_enrolled';select earned_marks,total_marks from wp_tutor_quiz_attempts;" >"$db.tsv"
done
diff db226.tsv restore226.tsv
cat restore226.tsv
echo 'Archivos y consultas coinciden'
END_FILE
docker exec wp226 sh /lab/install.sh
docker exec -d wp226 php -d memory_limit=768M -S 127.0.0.1:8226 /lab/router.php
docker exec wp226 php -d memory_limit=768M /usr/local/bin/wp eval-file /lab/test.php
sh backup.sh
