#!/bin/bash
# 停止授权系统后端服务

echo "================================"
echo "  停止授权系统后端服务"
echo "================================"

# 查找进程
if ps aux | grep -v grep | grep "app.py" > /dev/null; then
    echo "找到运行中的服务进程..."
    ps aux | grep -v grep | grep "app.py"
    echo ""

    # 停止进程
    pkill -f "app.py"

    # 等待进程结束
    sleep 2

    # 检查是否停止成功
    if ps aux | grep -v grep | grep "app.py" > /dev/null; then
        echo "⚠️  正常停止失败,强制终止..."
        pkill -9 -f "app.py"
        sleep 1
    fi

    # 再次检查
    if ps aux | grep -v grep | grep "app.py" > /dev/null; then
        echo "❌ 停止失败,请手动检查"
        exit 1
    else
        echo "✅ 服务已停止"
    fi
else
    echo "ℹ️  没有找到运行中的服务"
fi
