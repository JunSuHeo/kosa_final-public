package com.mes.acceptance;

import com.mes.domain.sales.entity.SalesOrder;
import com.mes.domain.sales.entity.SalesOrderDetail;
import com.mes.domain.sales.repository.SalesOrderRepository;
import com.mes.domain.shipment.entity.ShipmentPlan;
import com.mes.domain.shipment.repository.ShipmentPlanRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.data.redis.connection.RedisConnectionFactory;
import org.springframework.http.MediaType;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.context.WebApplicationContext;
import java.time.LocalDate;
import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;

@SpringBootTest(properties = {"management.health.redis.enabled=false", "spring.autoconfigure.exclude=org.springframework.boot.data.redis.autoconfigure.DataRedisReactiveAutoConfiguration"})
@Transactional
class ShipmentPlanOrderAcceptanceTest {
 @MockitoBean RedisConnectionFactory redis;
 @Autowired WebApplicationContext context;
 @Autowired SalesOrderRepository orders;
 @Autowired ShipmentPlanRepository plans;
 MockMvc mvc;
 @BeforeEach void setup() { mvc = MockMvcBuilders.webAppContextSetup(context).build(); }
 SalesOrder newOrder(String no) {
   SalesOrder o = SalesOrder.builder().orderNo(no).customerSq(99L).orderDate(LocalDate.now()).build();
   o.addDetail(SalesOrderDetail.builder().itemSq(99L).build());
   return orders.saveAndFlush(o);
 }
 void delete(Long id) throws Exception {
   mvc.perform(post("/api/sales-order/delete").contentType(MediaType.APPLICATION_JSON).content("{\"orderIds\":["+id+"]}"));
 }
 @Test void cannotDeleteOrderWithShipmentPlan() throws Exception {
   SalesOrder o = newOrder("accept-with-plan");
   plans.saveAndFlush(ShipmentPlan.builder().salesOrderDtlSq(o.getOrderDetails().get(0).getOrderDtlSq()).build());
   delete(o.getOrderSq());
   assertThat(orders.existsById(o.getOrderSq())).isTrue();
 }
 @Test void canDeleteOrderWithoutShipmentPlan() throws Exception {
   SalesOrder o = newOrder("accept-no-plan");
   delete(o.getOrderSq());
   orders.flush();
   assertThat(orders.existsById(o.getOrderSq())).isFalse();
 }
}
