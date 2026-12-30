import streamlit as st
import pymysql
import ssl
import pandas as pd
import plotly.express as px
from datetime import date, timedelta

st.set_page_config(page_title="花店管理系统", layout="wide")

def get_conn():
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return pymysql.connect(
        host="gateway01.ap-northeast-1.prod.aws.tidbcloud.com",
        port=4000,
        user="2kVJ8jSjb3XrNUi.root",
        password="ghP2CipibO6HMQXL",
        database="flower_shop",
        charset="utf8mb4",
        connect_timeout=20,
        read_timeout=20,
        write_timeout=20,
        ssl=ctx,
        cursorclass=pymysql.cursors.DictCursor
    )

def q(sql, params=None):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params or ())
            return cur.fetchall()
    finally:
        conn.close()

def ex(sql, params=None):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params or ())
        conn.commit()
    finally:
        conn.close()

st.title("中小型花店鲜花采购与订单保鲜期管理系统")

menu = st.sidebar.radio("功能导航", [
    "花材管理", "采购入库", "保鲜期预警", "订单管理", "数据看板", "订单导出"
])

if menu == "花材管理":
    st.header("花材管理")
    try:
        cats = q("SELECT DISTINCT category FROM flowers ORDER BY category")
        opts = ["全部"] + [c["category"] for c in cats]
        sel = st.selectbox("按品类筛选", opts)
        if sel == "全部":
            rows = q("SELECT * FROM flowers ORDER BY flower_id")
        else:
            rows = q("SELECT * FROM flowers WHERE category=%s ORDER BY flower_id", (sel,))
        st.dataframe(pd.DataFrame(rows), use_container_width=True)
    except Exception as e:
        st.error(f"查询失败：{e}")

    with st.form("add_flower"):
        st.subheader("新增花材")
        name = st.text_input("名称")
        category = st.text_input("品类")
        unit_price = st.number_input("销售单价", min_value=0.0, step=0.5)
        stock_qty = st.number_input("库存数量", min_value=0, step=1)
        shelf_life_days = st.number_input("标准保鲜天数", min_value=1, step=1)
        supplier = st.text_input("供应商")
        if st.form_submit_button("新增"):
            try:
                ex("INSERT INTO flowers(name,category,unit_price,stock_qty,shelf_life_days,supplier) VALUES(%s,%s,%s,%s,%s,%s)",
                   (name, category, unit_price, stock_qty, shelf_life_days, supplier))
                st.success("新增成功")
                st.rerun()
            except Exception as e:
                st.error(f"新增失败：{e}")

    try:
        flowers = q("SELECT flower_id, name FROM flowers ORDER BY flower_id")
        if flowers:
            fmap = {f'{f["flower_id"]}-{f["name"]}': f["flower_id"] for f in flowers}
            sel = st.selectbox("选择修改/删除花材", list(fmap.keys()))
            fid = fmap[sel]
            target = q("SELECT * FROM flowers WHERE flower_id=%s", (fid,))[0]
            with st.form("edit_flower"):
                price = st.number_input("新单价", value=float(target["unit_price"]), min_value=0.0)
                stock = st.number_input("新库存", value=int(target["stock_qty"]), min_value=0)
                shelf = st.number_input("新保鲜天数", value=int(target["shelf_life_days"]), min_value=1)
                c1, c2 = st.columns(2)
                if c1.form_submit_button("保存修改"):
                    ex("UPDATE flowers SET unit_price=%s, stock_qty=%s, shelf_life_days=%s WHERE flower_id=%s",
                       (price, stock, shelf, fid))
                    st.success("修改成功")
                    st.rerun()
                if c2.form_submit_button("删除"):
                    ex("DELETE FROM flowers WHERE flower_id=%s", (fid,))
                    st.success("删除成功")
                    st.rerun()
    except Exception as e:
        st.error(f"操作失败：{e}")

elif menu == "采购入库":
    st.header("采购入库")
    try:
        flowers = q("SELECT flower_id, name, shelf_life_days FROM flowers ORDER BY flower_id")
        fmap = {f'{f["flower_id"]}-{f["name"]}': f for f in flowers}
        with st.form("purchase"):
            sel = st.selectbox("花材", list(fmap.keys()))
            qty = st.number_input("数量", min_value=1, step=1)
            cost = st.number_input("采购进价", min_value=0.0, step=0.5)
            pdate = st.date_input("采购日期", value=date.today())
            if st.form_submit_button("提交入库"):
                f = fmap[sel]
                expiry = pdate + timedelta(days=int(f["shelf_life_days"]))
                ex("INSERT INTO purchases(flower_id,purchase_date,quantity,unit_cost,expiry_date) VALUES(%s,%s,%s,%s,%s)",
                   (f["flower_id"], pdate, qty, cost, expiry))
                ex("UPDATE flowers SET stock_qty=stock_qty+%s WHERE flower_id=%s", (qty, f["flower_id"]))
                st.success(f"入库成功，保鲜截止 {expiry}")
                st.rerun()
        rows = q("""SELECT p.purchase_id, f.name, p.purchase_date, p.quantity, p.unit_cost, p.expiry_date
                    FROM purchases p JOIN flowers f ON p.flower_id=f.flower_id ORDER BY p.purchase_id DESC""")
        st.dataframe(pd.DataFrame(rows), use_container_width=True)
    except Exception as e:
        st.error(f"采购操作失败：{e}")

elif menu == "保鲜期预警":
    st.header("保鲜期预警")
    th = st.slider("临期阈值（天）", 1, 7, 3)
    try:
        rows = q("""SELECT p.purchase_id, f.name, p.expiry_date,
                           DATEDIFF(p.expiry_date, CURDATE()) AS remain_days
                    FROM purchases p JOIN flowers f ON p.flower_id=f.flower_id
                    ORDER BY remain_days ASC""")
        df = pd.DataFrame(rows)
        if df.empty:
            st.info("暂无采购数据")
        else:
            df["状态"] = df["remain_days"].apply(lambda d: "已过期" if d < 0 else ("临期" if d <= th else "正常"))
            df["建议"] = df["remain_days"].apply(lambda d: "下架" if d < 0 else ("7折" if d <= 2 else ("8.5折" if d <= th else "-")))
            st.dataframe(df, use_container_width=True)
            st.bar_chart(df.set_index("name")["remain_days"])
    except Exception as e:
        st.error(f"预警失败：{e}")
elif menu == "订单管理":
    st.header("订单管理")
    try:
        flowers = q("SELECT flower_id, name, unit_price, stock_qty FROM flowers ORDER BY flower_id")
        fmap = {f'{f["flower_id"]}-{f["name"]}(库存{f["stock_qty"]})': f for f in flowers}
        with st.form("order_form"):
            cname = st.text_input("客户姓名")
            cphone = st.text_input("联系电话")
            addr = st.text_input("配送地址")
            n = st.number_input("明细行数", 1, 5, 1)
            items = []
            for i in range(int(n)):
                sel = st.selectbox(f"花材{i+1}", list(fmap.keys()), key=f"s{i}")
                qty = st.number_input(f"数量{i+1}", 1, step=1, key=f"q{i}")
                f = fmap[sel]
                items.append((f["flower_id"], qty, float(f["unit_price"]), f["name"], int(f["stock_qty"])))
            if st.form_submit_button("创建订单"):
                total = 0
                for fid, qty, price, name, stock in items:
                    if qty > stock:
                        st.error(f"{name} 库存不足")
                        st.stop()
                    total += qty * price
                conn = get_conn()
                try:
                    with conn.cursor() as cur:
                        cur.execute("INSERT INTO orders(customer_name,customer_phone,order_date,total_amount,status,delivery_address) VALUES(%s,%s,NOW(),%s,'待确认',%s)",
                                    (cname, cphone, total, addr))
                        oid = cur.lastrowid
                        for fid, qty, price, name, stock in items:
                            cur.execute("INSERT INTO order_items(order_id,flower_id,quantity,unit_price,subtotal) VALUES(%s,%s,%s,%s,%s)",
                                        (oid, fid, qty, price, qty * price))
                            cur.execute("UPDATE flowers SET stock_qty=stock_qty-%s WHERE flower_id=%s", (qty, fid))
                    conn.commit()
                    st.success("订单创建成功")
                    st.rerun()
                except Exception as e:
                    conn.rollback()
                    st.error(f"创建失败：{e}")
                finally:
                    conn.close()
    except Exception as e:
        st.error(f"订单失败：{e}")

    try:
        orders = q("SELECT * FROM orders ORDER BY order_id DESC")
        if orders:
            st.dataframe(pd.DataFrame(orders), use_container_width=True)
            oid = st.selectbox("选择订单", [o["order_id"] for o in orders])
            cur_status = q("SELECT status FROM orders WHERE order_id=%s", (oid,))[0]["status"]
            opts = ["待确认", "备货中", "配送中", "已完成", "已取消"]
            new_st = st.selectbox("目标状态", opts, index=opts.index(cur_status))
            if st.button("更新状态"):
                if new_st == "已取消" and cur_status != "已取消":
                    items = q("SELECT flower_id, quantity FROM order_items WHERE order_id=%s", (oid,))
                    conn = get_conn()
                    try:
                        with conn.cursor() as cur:
                            cur.execute("UPDATE orders SET status=%s WHERE order_id=%s", (new_st, oid))
                            for it in items:
                                cur.execute("UPDATE flowers SET stock_qty=stock_qty+%s WHERE flower_id=%s",
                                            (it["quantity"], it["flower_id"]))
                        conn.commit()
                        st.success("已取消并回滚库存")
                        st.rerun()
                    finally:
                        conn.close()
                else:
                    ex("UPDATE orders SET status=%s WHERE order_id=%s", (new_st, oid))
                    st.success("状态更新")
                    st.rerun()
            detail = q("""SELECT oi.item_id, f.name, oi.quantity, oi.unit_price, oi.subtotal
                          FROM order_items oi JOIN flowers f ON oi.flower_id=f.flower_id
                          WHERE oi.order_id=%s""", (oid,))
            st.dataframe(pd.DataFrame(detail), use_container_width=True)
    except Exception as e:
        st.error(f"订单列表失败：{e}")

elif menu == "数据看板":
    st.header("数据看板")
    try:
        fc = q("SELECT COUNT(*) c FROM flowers")[0]["c"]
        ss = q("SELECT COALESCE(SUM(stock_qty),0) s FROM flowers")[0]["s"]
        oc = q("SELECT COUNT(*) c FROM orders")[0]["c"]
        c1, c2, c3 = st.columns(3)
        c1.metric("花材总数", fc)
        c2.metric("库存总量", ss)
        c3.metric("订单总数", oc)

        pie = q("SELECT category, SUM(stock_qty) total_stock FROM flowers GROUP BY category")
        if pie:
            st.plotly_chart(px.pie(pd.DataFrame(pie), names="category", values="total_stock", title="品类库存饼图"), use_container_width=True)

        bar = q("""SELECT DATE(order_date) d, SUM(total_amount) amount
                   FROM orders WHERE status='已完成' GROUP BY DATE(order_date) ORDER BY d""")
        if bar:
            st.plotly_chart(px.bar(pd.DataFrame(bar), x="d", y="amount", title="营收柱状图"), use_container_width=True)
    except Exception as e:
        st.error(f"看板失败：{e}")

elif menu == "订单导出":
    st.header("订单导出")
    try:
        rows = q("""SELECT o.order_id AS 订单编号, o.customer_name AS 客户姓名,
                           o.customer_phone AS 联系电话, o.order_date AS 下单时间,
                           o.status AS 订单状态, o.delivery_address AS 配送地址,
                           f.name AS 花材名称, oi.quantity AS 数量,
                           oi.unit_price AS 成交单价, oi.subtotal AS 小计,
                           o.total_amount AS 订单总金额
                    FROM orders o
                    JOIN order_items oi ON o.order_id=oi.order_id
                    JOIN flowers f ON oi.flower_id=f.flower_id
                    ORDER BY o.order_id DESC""")
        df = pd.DataFrame(rows)
        st.dataframe(df, use_container_width=True)
        csv = df.to_csv(index=False).encode("utf-8-sig")
        st.download_button("下载订单CSV", csv, "orders.csv", "text/csv")
    except Exception as e:
        st.error(f"导出失败：{e}")