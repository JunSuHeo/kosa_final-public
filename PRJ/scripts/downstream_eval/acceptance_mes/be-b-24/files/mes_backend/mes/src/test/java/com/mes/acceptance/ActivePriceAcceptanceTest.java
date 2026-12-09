package com.mes.acceptance;

import com.mes.domain.unitprice.entity.PriceType;
import com.mes.domain.unitprice.entity.UnitPrice;
import com.mes.domain.unitprice.repository.UnitPriceRepository;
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
import java.math.BigDecimal;
import java.time.LocalDate;
import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;

@SpringBootTest(properties = {"management.health.redis.enabled=false", "spring.autoconfigure.exclude=org.springframework.boot.data.redis.autoconfigure.DataRedisReactiveAutoConfiguration"})
@Transactional
class ActivePriceAcceptanceTest {
 @MockitoBean RedisConnectionFactory redis;
 @Autowired WebApplicationContext context;
 @Autowired UnitPriceRepository prices;
 MockMvc mvc;
 @BeforeEach void setup() { mvc = MockMvcBuilders.webAppContextSetup(context).build(); }
 UnitPrice add(Long item, LocalDate end) {
   return prices.saveAndFlush(UnitPrice.builder().itemSq(item).priceType(PriceType.SALE).price(BigDecimal.TEN).startDate(LocalDate.now().minusDays(10)).endDate(end).useYn(true).build());
 }
 String result() throws Exception {
   return mvc.perform(post("/api/unit-price/active-list").contentType(MediaType.APPLICATION_JSON).content("{}"))
      .andExpect(org.springframework.test.web.servlet.result.MockMvcResultMatchers.status().isOk()).andReturn().getResponse().getContentAsString();
 }
 @Test void excludesExpiredPrice() throws Exception {
   UnitPrice p = add(800001L, LocalDate.now().minusDays(1));
   assertThat(result()).doesNotContain("\"unitPriceSq\":" + p.getUnitPriceSq());
 }
 @Test void includesPriceEndingToday() throws Exception {
   UnitPrice p = add(800002L, LocalDate.now());
   assertThat(result()).contains("\"unitPriceSq\":" + p.getUnitPriceSq());
 }
}
