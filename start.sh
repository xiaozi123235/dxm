#!/bin/bash
# 授权系统后端启动脚本

echo "================================"
echo "  授权系统后端启动脚本"
echo "  端口: 8888"
echo "================================"

# 检查Python3是否安装
if ! command -v python3 &> /dev/null
then
    echo "❌ Python3 未安装,请先安装Python3"
    exit 1
fi

echo "✅ Python3 已安装: $(python3 --version)"

# 检查依赖是否安装
echo ""
echo "检查Python依赖..."

if ! python3 -c "import flask" &> /dev/null; then
    echo "⚠️  Flask未安装,正在安装依赖..."
    pip3 install -r requirements.txt
else
    echo "✅ 依赖已安装"
fi

# 检查端口是否被占用
if netstat -tlnp 2>/dev/null | grep -q ":8888 "; then
    echo ""
    echo "⚠️  端口8888已被占用"
    echo "是否要停止占用该端口的进程? (y/n)"
    read -r answer
    if [ "$answer" = "y" ]; then
        pkill -f "app.py"
        echo "✅ 已停止旧进程"
        sleep 2
    else
        echo "❌ 启动取消"
        exit 1
    fi
fi

# 启动服务
echo ""
echo "🚀 启动服务..."
nohup python3 app.py > server.log 2>&1 &

# 等待服务启动
sleep 3

# 检查服务是否启动成功
if ps aux | grep -v grep | grep "app.py" > /dev/null; then
    echo "✅ 服务启动成功!"
    echo ""
    echo "📊 服务信息:"
    echo "   - 端口: 8888"
    echo "   - 日志: server.log"
    echo "   - 进程: $(ps aux | grep -v grep | grep app.py | awk '{print $2}')"
    echo ""
    echo "🔍 验证服务:"
    echo "   curl http://134.175.108.118:8888/api/health"
    echo ""
    echo "📝 查看日志:"
    echo "   tail -f server.log"
    echo ""
    echo "⏹️  停止服务:"
    echo "   pkill -f app.py"
else
    echo "❌ 服务启动失败,请查看日志:"
    echo "   tail server.log"
    exit 1
fi
