from flask import Flask, request, jsonify
from flask_cors import CORS
import pymysql
import hashlib
import secrets
import string
from datetime import datetime, timedelta
import jwt
from functools import wraps

app = Flask(__name__)
CORS(app)  # 允许跨域请求

# 配置
SECRET_KEY = secrets.token_hex(32)  # JWT密钥，生产环境应该固定
ADMIN_USERNAME = "admin"  # 管理员账号
ADMIN_PASSWORD = "admin123"  # 管理员密码，建议修改

# 数据库配置
DB_CONFIG = {
    'host': 'gz-cdb-arvr3l90.sql.tencentcdb.com',
    'user': 'root',
    'password': 'abcd1470',
    'database': 'dxm',
    'port': 29073,
    'charset': 'utf8mb4',
}

# 获取数据库连接
def get_db_connection():
    return pymysql.connect(**DB_CONFIG)

# 密码哈希
def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

# 生成JWT Token
def generate_token(user_id, username):
    payload = {
        'user_id': user_id,
        'username': username,
        'exp': datetime.utcnow() + timedelta(days=7)  # 7天有效期
    }
    return jwt.encode(payload, SECRET_KEY, algorithm='HS256')

# 验证JWT Token装饰器
def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = request.headers.get('Authorization')

        if not token:
            return jsonify({'success': False, 'message': '缺少Token'}), 401

        try:
            # 移除 "Bearer " 前缀
            if token.startswith('Bearer '):
                token = token[7:]

            data = jwt.decode(token, SECRET_KEY, algorithms=['HS256'])
            current_user_id = data['user_id']
            current_username = data['username']
        except jwt.ExpiredSignatureError:
            return jsonify({'success': False, 'message': 'Token已过期'}), 401
        except jwt.InvalidTokenError:
            return jsonify({'success': False, 'message': 'Token无效'}), 401

        return f(current_user_id, current_username, *args, **kwargs)

    return decorated

# 生成卡密
def generate_card_key():
    """生成格式: XXXX-XXXX-XXXX-XXXX"""
    chars = string.ascii_uppercase + string.digits
    parts = [''.join(secrets.choice(chars) for _ in range(4)) for _ in range(4)]
    return '-'.join(parts)

# ==================== API 路由 ====================

# 1. 用户注册
@app.route('/api/auth/register', methods=['POST'])
def register():
    try:
        data = request.get_json()
        username = data.get('username', '').strip()
        password = data.get('password', '').strip()

        if not username or not password:
            return jsonify({'success': False, 'message': '用户名和密码不能为空'})

        if len(username) < 3 or len(username) > 20:
            return jsonify({'success': False, 'message': '用户名长度必须在3-20之间'})

        if len(password) < 6:
            return jsonify({'success': False, 'message': '密码长度至少6位'})

        conn = get_db_connection()
        cursor = conn.cursor()

        # 检查用户名是否存在
        cursor.execute("SELECT id FROM users WHERE username = %s", (username,))
        if cursor.fetchone():
            cursor.close()
            conn.close()
            return jsonify({'success': False, 'message': '用户名已存在'})

        # 插入新用户
        password_hash = hash_password(password)
        cursor.execute(
            "INSERT INTO users (username, password_hash) VALUES (%s, %s)",
            (username, password_hash)
        )
        conn.commit()
        user_id = cursor.lastrowid

        cursor.close()
        conn.close()

        # 生成Token
        token = generate_token(user_id, username)

        return jsonify({
            'success': True,
            'message': '注册成功',
            'token': token,
            'username': username
        })

    except Exception as e:
        return jsonify({'success': False, 'message': f'注册失败: {str(e)}'})

# 2. 用户登录
@app.route('/api/auth/login', methods=['POST'])
def login():
    try:
        data = request.get_json()
        username = data.get('username', '').strip()
        password = data.get('password', '').strip()

        if not username or not password:
            return jsonify({'success': False, 'message': '用户名和密码不能为空'})

        conn = get_db_connection()
        cursor = conn.cursor(pymysql.cursors.DictCursor)

        # 查询用户
        password_hash = hash_password(password)
        cursor.execute(
            "SELECT id, username FROM users WHERE username = %s AND password_hash = %s",
            (username, password_hash)
        )
        user = cursor.fetchone()

        cursor.close()
        conn.close()

        if not user:
            return jsonify({'success': False, 'message': '用户名或密码错误'})

        # 生成Token
        token = generate_token(user['id'], user['username'])

        return jsonify({
            'success': True,
            'message': '登录成功',
            'token': token,
            'username': user['username']
        })

    except Exception as e:
        return jsonify({'success': False, 'message': f'登录失败: {str(e)}'})

# 3. 激活卡密
@app.route('/api/license/activate', methods=['POST'])
@token_required
def activate_license(current_user_id, current_username):
    try:
        data = request.get_json()
        card_key = data.get('cardKey', '').strip().upper()

        if not card_key:
            return jsonify({'success': False, 'message': '卡密不能为空'})

        conn = get_db_connection()
        cursor = conn.cursor(pymysql.cursors.DictCursor)

        # 查询卡密
        cursor.execute(
            "SELECT id, duration_days, is_used FROM card_keys WHERE card_key = %s",
            (card_key,)
        )
        card = cursor.fetchone()

        if not card:
            cursor.close()
            conn.close()
            return jsonify({'success': False, 'message': '卡密不存在'})

        if card['is_used']:
            cursor.close()
            conn.close()
            return jsonify({'success': False, 'message': '卡密已被使用'})

        # 标记卡密为已使用
        cursor.execute(
            "UPDATE card_keys SET is_used = 1, used_by = %s, used_at = NOW() WHERE id = %s",
            (current_user_id, card['id'])
        )

        # 计算到期时间
        expire_time = datetime.now() + timedelta(days=card['duration_days'])

        # 检查用户是否已有授权记录
        cursor.execute(
            "SELECT id, expire_time FROM user_licenses WHERE user_id = %s AND is_active = 1",
            (current_user_id,)
        )
        existing_license = cursor.fetchone()

        if existing_license:
            # 如果已有授权，延长时间
            current_expire = existing_license['expire_time']
            if current_expire > datetime.now():
                # 从当前到期时间延长
                new_expire_time = current_expire + timedelta(days=card['duration_days'])
            else:
                # 已过期，从现在开始计算
                new_expire_time = expire_time

            cursor.execute(
                "UPDATE user_licenses SET expire_time = %s WHERE id = %s",
                (new_expire_time, existing_license['id'])
            )
        else:
            # 创建新授权记录
            cursor.execute(
                "INSERT INTO user_licenses (user_id, expire_time, card_key_id) VALUES (%s, %s, %s)",
                (current_user_id, expire_time, card['id'])
            )

        conn.commit()
        cursor.close()
        conn.close()

        return jsonify({
            'success': True,
            'message': f'激活成功！已添加 {card["duration_days"]} 天使用时长',
            'expireTime': expire_time.strftime('%Y-%m-%d %H:%M:%S')
        })

    except Exception as e:
        return jsonify({'success': False, 'message': f'激活失败: {str(e)}'})

# 4. 验证授权状态
@app.route('/api/license/verify', methods=['GET'])
@token_required
def verify_license(current_user_id, current_username):
    try:
        conn = get_db_connection()
        cursor = conn.cursor(pymysql.cursors.DictCursor)

        cursor.execute(
            "SELECT expire_time, is_active FROM user_licenses WHERE user_id = %s AND is_active = 1",
            (current_user_id,)
        )
        license_info = cursor.fetchone()

        cursor.close()
        conn.close()

        if not license_info:
            return jsonify({
                'success': True,
                'isValid': False,
                'message': '未激活授权'
            })

        expire_time = license_info['expire_time']
        is_valid = expire_time > datetime.now()

        return jsonify({
            'success': True,
            'isValid': is_valid,
            'expireTime': expire_time.strftime('%Y-%m-%d %H:%M:%S'),
            'remainingDays': (expire_time - datetime.now()).days if is_valid else 0
        })

    except Exception as e:
        return jsonify({'success': False, 'message': f'验证失败: {str(e)}'})

# 5. 获取授权信息
@app.route('/api/license/info', methods=['GET'])
@token_required
def get_license_info(current_user_id, current_username):
    try:
        conn = get_db_connection()
        cursor = conn.cursor(pymysql.cursors.DictCursor)

        cursor.execute(
            """
            SELECT ul.expire_time, ul.is_active, ul.created_at,
                   ck.card_key, ck.duration_days
            FROM user_licenses ul
            LEFT JOIN card_keys ck ON ul.card_key_id = ck.id
            WHERE ul.user_id = %s AND ul.is_active = 1
            """,
            (current_user_id,)
        )
        license_info = cursor.fetchone()

        cursor.close()
        conn.close()

        if not license_info:
            return jsonify({
                'success': True,
                'hasLicense': False,
                'message': '未激活授权'
            })

        expire_time = license_info['expire_time']
        is_valid = expire_time > datetime.now()

        return jsonify({
            'success': True,
            'hasLicense': True,
            'isValid': is_valid,
            'expireTime': expire_time.strftime('%Y-%m-%d %H:%M:%S'),
            'activatedAt': license_info['created_at'].strftime('%Y-%m-%d %H:%M:%S'),
            'remainingDays': max(0, (expire_time - datetime.now()).days)
        })

    except Exception as e:
        return jsonify({'success': False, 'message': f'获取信息失败: {str(e)}'})

# 6. 管理员生成卡密
@app.route('/api/admin/generate-keys', methods=['POST'])
def admin_generate_keys():
    try:
        data = request.get_json()
        admin_username = data.get('adminUsername', '')
        admin_password = data.get('adminPassword', '')
        count = data.get('count', 1)
        duration_days = data.get('durationDays', 30)

        # 验证管理员账号
        if admin_username != ADMIN_USERNAME or admin_password != ADMIN_PASSWORD:
            return jsonify({'success': False, 'message': '管理员账号或密码错误'})

        if count < 1 or count > 100:
            return jsonify({'success': False, 'message': '生成数量必须在1-100之间'})

        if duration_days < 1 or duration_days > 3650:
            return jsonify({'success': False, 'message': '时长必须在1-3650天之间'})

        conn = get_db_connection()
        cursor = conn.cursor()

        generated_keys = []
        for _ in range(count):
            card_key = generate_card_key()
            cursor.execute(
                "INSERT INTO card_keys (card_key, duration_days) VALUES (%s, %s)",
                (card_key, duration_days)
            )
            generated_keys.append({
                'cardKey': card_key,
                'durationDays': duration_days
            })

        conn.commit()
        cursor.close()
        conn.close()

        return jsonify({
            'success': True,
            'message': f'成功生成 {count} 个卡密',
            'keys': generated_keys
        })

    except Exception as e:
        return jsonify({'success': False, 'message': f'生成失败: {str(e)}'})

# 7. 管理员查询所有卡密
@app.route('/api/admin/keys', methods=['POST'])
def admin_list_keys():
    try:
        data = request.get_json()
        admin_username = data.get('adminUsername', '')
        admin_password = data.get('adminPassword', '')

        # 验证管理员账号
        if admin_username != ADMIN_USERNAME or admin_password != ADMIN_PASSWORD:
            return jsonify({'success': False, 'message': '管理员账号或密码错误'})

        conn = get_db_connection()
        cursor = conn.cursor(pymysql.cursors.DictCursor)

        cursor.execute(
            """
            SELECT ck.id, ck.card_key, ck.duration_days, ck.is_used,
                   ck.used_at, ck.created_at, u.username
            FROM card_keys ck
            LEFT JOIN users u ON ck.used_by = u.id
            ORDER BY ck.created_at DESC
            LIMIT 100
            """
        )
        keys = cursor.fetchall()

        # 转换datetime为字符串
        for key in keys:
            if key['used_at']:
                key['used_at'] = key['used_at'].strftime('%Y-%m-%d %H:%M:%S')
            if key['created_at']:
                key['created_at'] = key['created_at'].strftime('%Y-%m-%d %H:%M:%S')

        cursor.close()
        conn.close()

        return jsonify({
            'success': True,
            'keys': keys
        })

    except Exception as e:
        return jsonify({'success': False, 'message': f'查询失败: {str(e)}'})

# 8. 健康检查
@app.route('/api/health', methods=['GET'])
def health_check():
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT 1")
        cursor.close()
        conn.close()

        return jsonify({
            'success': True,
            'message': 'API服务运行正常',
            'database': '连接正常'
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'message': 'API服务异常',
            'error': str(e)
        })

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8888, debug=True)
